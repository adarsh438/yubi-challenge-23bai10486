"""Isolated NumPy vectorized fast path for high-throughput deterministic batch pricing.

Note: This is the ONLY runtime module permitted to import NumPy. All reference
cash-flow generation and money math remains pure Decimal elsewhere.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from threading import RLock
from typing import Sequence

import numpy as np
from numpy.typing import NDArray

from bond_engine.calendar import HolidayCalendar, get_calendar
from bond_engine.errors import FastPathError, InvalidMarketDataError, YieldConvergenceError
from bond_engine.models import BondTermSheet, Frequency, StructureType
from bond_engine.pricing.decimal_pricer import prepare_cash_flows
from bond_engine.schedule.cache import DEFAULT_SCHEDULE_CACHE, ScheduleCache

_CHUNK_SIZE = 16384


@dataclass(frozen=True, slots=True)
class GeometryTemplate:
    """Cached unit-notional schedule geometry compiled to float64 arrays."""

    periods: NDArray[np.float64]
    unit_coupon_factors: NDArray[np.float64]
    unit_principal_factors: NDArray[np.float64]
    first_period_coupon_factor: float
    accrued_coupon_factor: float
    is_ex_coupon: bool
    freq_value: float


@dataclass(frozen=True, slots=True)
class CompiledBondVectors:
    """Materialized cash-flow vectors for a single bond ready for vectorized batching."""

    periods: NDArray[np.float64]
    amounts: NDArray[np.float64]
    accrued_interest: float
    face_value: float
    freq_value: float


@dataclass(frozen=True, slots=True)
class FastBatchResult:
    """Deterministic vectorized batch pricing and risk outputs ordered 0..N-1."""

    ytm: NDArray[np.float64]
    clean_price: NDArray[np.float64]
    dirty_price: NDArray[np.float64]
    accrued_interest: NDArray[np.float64]
    clean_price_pct: NDArray[np.float64]
    macaulay_duration: NDArray[np.float64]
    modified_duration: NDArray[np.float64]
    convexity: NDArray[np.float64]
    dv01: NDArray[np.float64]

    def checksum_bytes(self) -> bytes:
        """Deterministic byte digest of all output arrays."""
        return b"".join(
            [
                self.ytm.tobytes(),
                self.clean_price.tobytes(),
                self.dirty_price.tobytes(),
                self.accrued_interest.tobytes(),
                self.clean_price_pct.tobytes(),
                self.macaulay_duration.tobytes(),
                self.modified_duration.tobytes(),
                self.convexity.tobytes(),
                self.dv01.tobytes(),
            ]
        )


class GeometryBatchCache:
    """Deterministic LRU cache of unit-notional float64 schedule geometries."""

    def __init__(self, maxsize: int = 32768) -> None:
        self._maxsize = maxsize
        self._store: OrderedDict[tuple[object, ...], GeometryTemplate] = OrderedDict()
        self._lock = RLock()
        self.hits = 0
        self.misses = 0

    def get_or_compile_template(
        self,
        term_sheet: BondTermSheet,
        settlement_date: date,
        *,
        calendar: HolidayCalendar | None = None,
        schedule_cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
    ) -> GeometryTemplate:
        """Return cached unit-notional float64 GeometryTemplate for a BULLET bond."""
        cal = calendar if calendar is not None else get_calendar(term_sheet.calendar_id)
        geom_key: tuple[object, ...] = (
            "BULLET_GEOM",
            term_sheet.issue_date,
            term_sheet.effective_dated_date,
            term_sheet.maturity_date,
            term_sheet.first_coupon_date,
            term_sheet.penultimate_coupon_date,
            term_sheet.frequency,
            term_sheet.day_count,
            term_sheet.business_day_convention,
            cal.cache_key(),
            term_sheet.end_of_month,
            term_sheet.stub_rule,
            term_sheet.ex_coupon_days,
            settlement_date,
        )
        with self._lock:
            tmpl = self._store.get(geom_key)
            if tmpl is not None:
                self.hits += 1
                self._store.move_to_end(geom_key)
                return tmpl
            self.misses += 1

        unit_sheet = BondTermSheet(
            bond_id="__GEOM__",
            face_value=Decimal("1"),
            coupon_rate=Decimal("0") if term_sheet.frequency == Frequency.ZERO else Decimal("1"),
            frequency=term_sheet.frequency,
            issue_date=term_sheet.issue_date,
            maturity_date=term_sheet.maturity_date,
            first_coupon_date=term_sheet.first_coupon_date,
            penultimate_coupon_date=term_sheet.penultimate_coupon_date,
            dated_date=term_sheet.dated_date,
            day_count=term_sheet.day_count,
            business_day_convention=term_sheet.business_day_convention,
            calendar_id=term_sheet.calendar_id,
            end_of_month=term_sheet.end_of_month,
            stub_rule=term_sheet.stub_rule,
            ex_coupon_days=term_sheet.ex_coupon_days,
        )
        prep = prepare_cash_flows(
            unit_sheet, settlement_date, calendar=cal, cache=schedule_cache
        )
        periods = np.array([float(p) for p in prep.periods], dtype=np.float64)
        unit_cpn = np.array([float(cf.coupon_amount) for cf in prep.cash_flows], dtype=np.float64)
        if prep.is_ex_coupon and len(unit_cpn) > 0:
            unit_cpn[0] = 0.0
        unit_prin = np.array([float(cf.principal_amount) for cf in prep.cash_flows], dtype=np.float64)
        m_val = 1.0 if term_sheet.frequency == Frequency.ZERO else float(term_sheet.frequency.value)
        tmpl = GeometryTemplate(
            periods=periods,
            unit_coupon_factors=unit_cpn,
            unit_principal_factors=unit_prin,
            first_period_coupon_factor=float(prep.accrued_interest),
            accrued_coupon_factor=float(prep.accrued_interest),
            is_ex_coupon=prep.is_ex_coupon,
            freq_value=m_val,
        )
        with self._lock:
            self._store[geom_key] = tmpl
            if len(self._store) > self._maxsize:
                self._store.popitem(last=False)
        return tmpl

    def get_or_compile(
        self,
        term_sheet: BondTermSheet,
        settlement_date: date,
        *,
        calendar: HolidayCalendar | None = None,
        schedule_cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
    ) -> CompiledBondVectors:
        cal = calendar if calendar is not None else get_calendar(term_sheet.calendar_id)
        if term_sheet.structure == StructureType.BULLET:
            tmpl = self.get_or_compile_template(
                term_sheet, settlement_date, calendar=cal, schedule_cache=schedule_cache
            )
            face_f = float(term_sheet.face_value)
            cpn_f = float(term_sheet.coupon_rate)
            amounts = face_f * (cpn_f * tmpl.unit_coupon_factors + tmpl.unit_principal_factors)
            accrued_f = face_f * cpn_f * tmpl.accrued_coupon_factor
            return CompiledBondVectors(
                periods=tmpl.periods,
                amounts=amounts,
                accrued_interest=accrued_f,
                face_value=face_f,
                freq_value=tmpl.freq_value,
            )

        # Amortizing bonds compile directly via prepared Decimal cash flows
        prep = prepare_cash_flows(term_sheet, settlement_date, calendar=cal, cache=schedule_cache)
        m_val = 1.0 if term_sheet.frequency == Frequency.ZERO else float(term_sheet.frequency.value)
        return CompiledBondVectors(
            periods=np.array([float(p) for p in prep.periods], dtype=np.float64),
            amounts=np.array([float(a) for a in prep.amounts], dtype=np.float64),
            accrued_interest=float(prep.accrued_interest),
            face_value=float(term_sheet.face_value),
            freq_value=m_val,
        )

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self.hits = 0
            self.misses = 0


DEFAULT_BATCH_CACHE = GeometryBatchCache()


def price_compiled_tensors(
    periods: NDArray[np.float64],
    amounts: NDArray[np.float64],
    accrued: NDArray[np.float64],
    face_values: NDArray[np.float64],
    freqs: NDArray[np.float64],
    ytms: NDArray[np.float64],
    *,
    chunk_size: int = _CHUNK_SIZE,
) -> FastBatchResult:
    """Vectorized chunked pricing and analytical risk over compiled (N, K) float64 arrays."""
    n = ytms.shape[0]
    if not np.all(np.isfinite(ytms)):
        raise InvalidMarketDataError("Vectorized batch contains NaN or Inf yields")
    if np.any(1.0 + ytms / freqs <= 0.0):
        raise InvalidMarketDataError("Vectorized batch contains yield at/below compounding pole 1 + y/m <= 0")

    dirty_out = np.empty(n, dtype=np.float64)
    clean_out = np.empty(n, dtype=np.float64)
    clean_pct_out = np.empty(n, dtype=np.float64)
    mac_out = np.empty(n, dtype=np.float64)
    mod_out = np.empty(n, dtype=np.float64)
    conv_out = np.empty(n, dtype=np.float64)
    dv01_out = np.empty(n, dtype=np.float64)

    for start in range(0, n, chunk_size):
        end = min(start + chunk_size, n)
        p_c = periods[start:end]
        a_c = amounts[start:end]
        acc_c = accrued[start:end]
        f_c = face_values[start:end]
        m_c = freqs[start:end, None]
        y_c = ytms[start:end, None]

        base = 1.0 + y_c / m_c
        # Zero-padded tail entries have a_c == 0.0 and p_c == 0.0 -> df == 1.0, pv == 0.0.
        df = np.power(base, -p_c)
        pv = a_c * df
        dirty = np.sum(pv, axis=1)
        clean = dirty - acc_c
        clean_pct = clean * (100.0 / f_c)

        t_mat = p_c / m_c
        mac_dur = np.sum(t_mat * pv, axis=1) / dirty
        base_1d = base[:, 0]
        mod_dur = mac_dur / base_1d
        conv = np.sum(t_mat * (t_mat + 1.0 / m_c) * pv, axis=1) / (dirty * base_1d * base_1d)
        dv01 = mod_dur * dirty * 1e-4

        dirty_out[start:end] = dirty
        clean_out[start:end] = clean
        clean_pct_out[start:end] = clean_pct
        mac_out[start:end] = mac_dur
        mod_out[start:end] = mod_dur
        conv_out[start:end] = conv
        dv01_out[start:end] = dv01

    return FastBatchResult(
        ytm=ytms.copy(),
        clean_price=clean_out,
        dirty_price=dirty_out,
        accrued_interest=accrued.copy(),
        clean_price_pct=clean_pct_out,
        macaulay_duration=mac_out,
        modified_duration=mod_out,
        convexity=conv_out,
        dv01=dv01_out,
    )


def solve_ytm_compiled_tensors(
    periods: NDArray[np.float64],
    amounts: NDArray[np.float64],
    accrued: NDArray[np.float64],
    face_values: NDArray[np.float64],
    freqs: NDArray[np.float64],
    target_prices: NDArray[np.float64],
    *,
    price_type: str = "clean",
    initial_guess: NDArray[np.float64] | None = None,
    chunk_size: int = _CHUNK_SIZE,
) -> FastBatchResult:
    """Vectorized safeguarded Newton + bisection YTM solver over compiled (N, K) arrays."""
    n = target_prices.shape[0]
    if not np.all(np.isfinite(target_prices)):
        raise InvalidMarketDataError("Target prices contain NaN or Inf")
    if price_type == "clean":
        target_dirty = target_prices + accrued
    elif price_type == "dirty":
        target_dirty = target_prices.copy()
    else:
        raise FastPathError(f"Unsupported price_type: {price_type!r}")

    if np.any(target_dirty <= 0.0):
        raise InvalidMarketDataError("All target dirty prices must be strictly positive")

    ytms_out = np.empty(n, dtype=np.float64)

    for start in range(0, n, chunk_size):
        end = min(start + chunk_size, n)
        b = end - start
        p_c = periods[start:end]
        a_c = amounts[start:end]
        m_c = freqs[start:end]
        m_2d = m_c[:, None]
        td = target_dirty[start:end]
        pole = -m_c

        guess = (
            initial_guess[start:end].copy()
            if initial_guess is not None
            else np.full(b, 0.05, dtype=np.float64)
        )
        guess = np.where(guess <= pole, 0.05, guess)

        def eval_batch(y_vec: NDArray[np.float64]) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
            base = 1.0 + y_vec[:, None] / m_2d
            df = np.power(base, -p_c)
            pv = a_c * df
            f_val = np.sum(pv, axis=1) - td
            df_val = -np.sum((p_c / m_2d) * pv, axis=1) / base[:, 0]
            return f_val, df_val

        f_g, _ = eval_batch(guess)
        lo = guess.copy()
        hi = guess.copy()

        # Bracket upper yields where f_g > 0
        need_hi = f_g > 0.0
        hi = np.where(need_hi, np.maximum(guess + 0.05, 0.10), hi)
        for _ in range(60):
            if not np.any(need_hi):
                break
            f_hi, _ = eval_batch(hi)
            still = need_hi & (f_hi > 0.0)
            if not np.any(still):
                break
            lo = np.where(still, hi, lo)
            hi = np.where(still, hi * 2.0 + 0.1, hi)
            need_hi = still
        else:
            raise YieldConvergenceError("Failed to bracket upper yield in vectorized solver")

        # Bracket lower yields where f_g < 0
        need_lo = f_g < 0.0
        lo = np.where(need_lo, guess - 0.05, lo)
        for _ in range(60):
            if not np.any(need_lo):
                break
            lo = np.where(need_lo & (lo <= pole), pole + 0.5 * (hi - pole), lo)
            f_lo, _ = eval_batch(lo)
            still = need_lo & (f_lo < 0.0)
            if not np.any(still):
                break
            hi = np.where(still, lo, hi)
            step = np.maximum(0.05, (guess - lo) * 2.0)
            cand = lo - step
            lo = np.where(still, np.where(cand > pole, cand, pole + 0.25 * (lo - pole)), lo)
            need_lo = still
        else:
            raise YieldConvergenceError("Failed to bracket lower yield in vectorized solver")

        y = 0.5 * (lo + hi)
        prev_step = hi - lo
        tol = 1e-13 * np.maximum(1.0, td)

        for _ in range(120):
            f_val, f_prime = eval_batch(y)
            converged = (np.abs(f_val) <= tol) | ((hi - lo) <= 1e-14)
            if np.all(converged):
                break

            lo = np.where((~converged) & (f_val > 0.0), y, lo)
            hi = np.where((~converged) & (f_val <= 0.0), y, hi)

            safe_fp = np.where(f_prime != 0.0, f_prime, -1.0)
            cand = y - f_val / safe_fp
            step = np.abs(cand - y)
            newton_ok = (f_prime != 0.0) & (cand > lo) & (cand < hi) & (step < 0.9 * prev_step)
            mid = 0.5 * (lo + hi)
            y_next = np.where(converged, y, np.where(newton_ok, cand, mid))
            prev_step = np.where(newton_ok, step, 0.5 * (hi - lo))
            y = y_next

        ytms_out[start:end] = y

    return price_compiled_tensors(
        periods, amounts, accrued, face_values, freqs, ytms_out, chunk_size=chunk_size
    )


def price_batch_fast(
    bonds: Sequence[BondTermSheet],
    settlement_dates: Sequence[date] | date,
    ytms: Sequence[Decimal | int | str | float],
    *,
    cache: GeometryBatchCache | None = DEFAULT_BATCH_CACHE,
    schedule_cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> FastBatchResult:
    """Price an arbitrary batch of bonds deterministically using bucketed NumPy vectorization."""
    n = len(bonds)
    if n == 0:
        empty = np.empty(0, dtype=np.float64)
        return FastBatchResult(empty, empty, empty, empty, empty, empty, empty, empty, empty)

    if len(ytms) != n:
        raise FastPathError(f"Length mismatch: {n} bonds vs {len(ytms)} ytms")

    if isinstance(settlement_dates, date):
        settle_list = [settlement_dates] * n
    else:
        if len(settlement_dates) != n:
            raise FastPathError(f"Length mismatch: {n} bonds vs {len(settlement_dates)} settlement_dates")
        settle_list = list(settlement_dates)

    y_arr = np.empty(n, dtype=np.float64)
    for i, y in enumerate(ytms):
        if isinstance(y, bool):
            raise InvalidMarketDataError("Yield cannot be boolean")
        val = float(y)
        if not np.isfinite(val):
            raise InvalidMarketDataError(f"Yield at index {i} is not finite: {y!r}")
        y_arr[i] = val

    batch_cache = cache if cache is not None else GeometryBatchCache(maxsize=4096)

    ytm_out = np.empty(n, dtype=np.float64)
    clean_out = np.empty(n, dtype=np.float64)
    dirty_out = np.empty(n, dtype=np.float64)
    acc_out = np.empty(n, dtype=np.float64)
    clean_pct_out = np.empty(n, dtype=np.float64)
    mac_out = np.empty(n, dtype=np.float64)
    mod_out = np.empty(n, dtype=np.float64)
    conv_out = np.empty(n, dtype=np.float64)
    dv01_out = np.empty(n, dtype=np.float64)

    cal_lookup: dict[str, HolidayCalendar] = {}
    bullet_groups: dict[tuple[object, ...], tuple[BondTermSheet, date, HolidayCalendar, list[int]]] = {}
    amort_items: list[tuple[int, CompiledBondVectors]] = []

    for idx, (bond, s_dt) in enumerate(zip(bonds, settle_list)):
        cal = cal_lookup.get(bond.calendar_id)
        if cal is None:
            cal = get_calendar(bond.calendar_id)
            cal_lookup[bond.calendar_id] = cal

        if bond.structure == StructureType.BULLET:
            gkey = (
                bond.issue_date,
                bond.dated_date,
                bond.maturity_date,
                bond.first_coupon_date,
                bond.penultimate_coupon_date,
                bond.frequency,
                bond.day_count,
                bond.business_day_convention,
                bond.calendar_id,
                bond.end_of_month,
                bond.stub_rule,
                bond.ex_coupon_days,
                s_dt,
            )
            entry = bullet_groups.get(gkey)
            if entry is None:
                bullet_groups[gkey] = (bond, s_dt, cal, [idx])
            else:
                entry[3].append(idx)
        else:
            amort_items.append(
                (idx, batch_cache.get_or_compile(bond, s_dt, calendar=cal, schedule_cache=schedule_cache))
            )

    # Resolve GeometryTemplate ONCE per unique bullet structure and bucket by cash-flow length K
    length_buckets: dict[int, list[tuple[GeometryTemplate, list[int]]]] = {}
    for gkey in bullet_groups:
        rep_bond, s_dt, cal, indices = bullet_groups[gkey]
        tmpl = batch_cache.get_or_compile_template(
            rep_bond, s_dt, calendar=cal, schedule_cache=schedule_cache
        )
        k = len(tmpl.periods)
        length_buckets.setdefault(k, []).append((tmpl, indices))

    # Process bullet groups vectorized by cash-flow length K (preserving deterministic index scatter)
    for k in sorted(length_buckets.keys()):
        grp_list = length_buckets[k]
        total_b = sum(len(idxs) for _, idxs in grp_list)
        p_mat = np.empty((total_b, k), dtype=np.float64)
        a_mat = np.empty((total_b, k), dtype=np.float64)
        acc_vec = np.empty(total_b, dtype=np.float64)
        face_vec = np.empty(total_b, dtype=np.float64)
        freq_vec = np.empty(total_b, dtype=np.float64)
        all_indices = np.empty(total_b, dtype=np.int64)

        cursor = 0
        for tmpl, indices in grp_list:
            m_len = len(indices)
            end = cursor + m_len
            idx_slice = np.array(indices, dtype=np.int64)
            all_indices[cursor:end] = idx_slice

            faces = np.fromiter((float(bonds[i].face_value) for i in indices), dtype=np.float64, count=m_len)
            cpns = np.fromiter((float(bonds[i].coupon_rate) for i in indices), dtype=np.float64, count=m_len)

            p_mat[cursor:end] = tmpl.periods
            a_mat[cursor:end] = faces[:, None] * (
                cpns[:, None] * tmpl.unit_coupon_factors[None, :] + tmpl.unit_principal_factors[None, :]
            )
            acc_vec[cursor:end] = faces * cpns * tmpl.accrued_coupon_factor
            face_vec[cursor:end] = faces
            freq_vec[cursor:end] = tmpl.freq_value
            cursor = end

        y_vec = y_arr[all_indices]
        res = price_compiled_tensors(p_mat, a_mat, acc_vec, face_vec, freq_vec, y_vec)
        ytm_out[all_indices] = res.ytm
        clean_out[all_indices] = res.clean_price
        dirty_out[all_indices] = res.dirty_price
        acc_out[all_indices] = res.accrued_interest
        clean_pct_out[all_indices] = res.clean_price_pct
        mac_out[all_indices] = res.macaulay_duration
        mod_out[all_indices] = res.modified_duration
        conv_out[all_indices] = res.convexity
        dv01_out[all_indices] = res.dv01

    if amort_items:
        amort_buckets: dict[int, list[tuple[int, CompiledBondVectors]]] = {}
        for orig_idx, comp in amort_items:
            amort_buckets.setdefault(len(comp.periods), []).append((orig_idx, comp))
        for k in sorted(amort_buckets.keys()):
            items_k = amort_buckets[k]
            b = len(items_k)
            p_mat = np.empty((b, k), dtype=np.float64)
            a_mat = np.empty((b, k), dtype=np.float64)
            acc_vec = np.empty(b, dtype=np.float64)
            face_vec = np.empty(b, dtype=np.float64)
            freq_vec = np.empty(b, dtype=np.float64)
            idx_arr = np.empty(b, dtype=np.int64)
            for row_i, (orig_idx, c) in enumerate(items_k):
                idx_arr[row_i] = orig_idx
                p_mat[row_i] = c.periods
                a_mat[row_i] = c.amounts
                acc_vec[row_i] = c.accrued_interest
                face_vec[row_i] = c.face_value
                freq_vec[row_i] = c.freq_value
            res = price_compiled_tensors(p_mat, a_mat, acc_vec, face_vec, freq_vec, y_arr[idx_arr])
            ytm_out[idx_arr] = res.ytm
            clean_out[idx_arr] = res.clean_price
            dirty_out[idx_arr] = res.dirty_price
            acc_out[idx_arr] = res.accrued_interest
            clean_pct_out[idx_arr] = res.clean_price_pct
            mac_out[idx_arr] = res.macaulay_duration
            mod_out[idx_arr] = res.modified_duration
            conv_out[idx_arr] = res.convexity
            dv01_out[idx_arr] = res.dv01

    return FastBatchResult(
        ytm=ytm_out,
        clean_price=clean_out,
        dirty_price=dirty_out,
        accrued_interest=acc_out,
        clean_price_pct=clean_pct_out,
        macaulay_duration=mac_out,
        modified_duration=mod_out,
        convexity=conv_out,
        dv01=dv01_out,
    )


def solve_batch_ytm_fast(
    bonds: Sequence[BondTermSheet],
    settlement_dates: Sequence[date] | date,
    target_prices: Sequence[Decimal | int | str | float],
    *,
    price_type: str = "clean",
    cache: GeometryBatchCache | None = DEFAULT_BATCH_CACHE,
    schedule_cache: ScheduleCache | None = DEFAULT_SCHEDULE_CACHE,
) -> FastBatchResult:
    """Solve YTM and compute full risk across a batch using vectorized fast path."""
    n = len(bonds)
    if n == 0:
        empty = np.empty(0, dtype=np.float64)
        return FastBatchResult(empty, empty, empty, empty, empty, empty, empty, empty, empty)
    if len(target_prices) != n:
        raise FastPathError(f"Length mismatch: {n} bonds vs {len(target_prices)} target_prices")

    settle_list = [settlement_dates] * n if isinstance(settlement_dates, date) else list(settlement_dates)
    if len(settle_list) != n:
        raise FastPathError(f"Length mismatch: {n} bonds vs {len(settle_list)} settlement_dates")

    px_arr = np.empty(n, dtype=np.float64)
    for i, px in enumerate(target_prices):
        if isinstance(px, bool):
            raise InvalidMarketDataError("Target price cannot be boolean")
        val = float(px)
        if not np.isfinite(val):
            raise InvalidMarketDataError(f"Target price at index {i} is not finite: {px!r}")
        px_arr[i] = val

    batch_cache = cache if cache is not None else GeometryBatchCache(maxsize=4096)
    compiled = [
        batch_cache.get_or_compile(bond, s_dt, schedule_cache=schedule_cache)
        for bond, s_dt in zip(bonds, settle_list)
    ]

    buckets: dict[int, list[int]] = {}
    for idx, comp in enumerate(compiled):
        buckets.setdefault(len(comp.periods), []).append(idx)

    ytm_out = np.empty(n, dtype=np.float64)
    clean_out = np.empty(n, dtype=np.float64)
    dirty_out = np.empty(n, dtype=np.float64)
    acc_out = np.empty(n, dtype=np.float64)
    clean_pct_out = np.empty(n, dtype=np.float64)
    mac_out = np.empty(n, dtype=np.float64)
    mod_out = np.empty(n, dtype=np.float64)
    conv_out = np.empty(n, dtype=np.float64)
    dv01_out = np.empty(n, dtype=np.float64)

    for k in sorted(buckets.keys()):
        indices = buckets[k]
        b = len(indices)
        p_mat = np.empty((b, k), dtype=np.float64)
        a_mat = np.empty((b, k), dtype=np.float64)
        acc_vec = np.empty(b, dtype=np.float64)
        face_vec = np.empty(b, dtype=np.float64)
        freq_vec = np.empty(b, dtype=np.float64)
        for row_i, orig_idx in enumerate(indices):
            c = compiled[orig_idx]
            p_mat[row_i] = c.periods
            a_mat[row_i] = c.amounts
            acc_vec[row_i] = c.accrued_interest
            face_vec[row_i] = c.face_value
            freq_vec[row_i] = c.freq_value
        idx_arr = np.array(indices, dtype=np.int64)
        solved = solve_ytm_compiled_tensors(
            p_mat, a_mat, acc_vec, face_vec, freq_vec, px_arr[idx_arr], price_type=price_type
        )
        ytm_out[idx_arr] = solved.ytm
        clean_out[idx_arr] = solved.clean_price
        dirty_out[idx_arr] = solved.dirty_price
        acc_out[idx_arr] = solved.accrued_interest
        clean_pct_out[idx_arr] = solved.clean_price_pct
        mac_out[idx_arr] = solved.macaulay_duration
        mod_out[idx_arr] = solved.modified_duration
        conv_out[idx_arr] = solved.convexity
        dv01_out[idx_arr] = solved.dv01

    return FastBatchResult(
        ytm=ytm_out,
        clean_price=clean_out,
        dirty_price=dirty_out,
        accrued_interest=acc_out,
        clean_price_pct=clean_pct_out,
        macaulay_duration=mac_out,
        modified_duration=mod_out,
        convexity=conv_out,
        dv01=dv01_out,
    )
