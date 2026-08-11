# Patrimoine — Valorisation live (infra) Implementation Plan

> TDD, commit after each task. `- [ ]` steps. All tests are NETWORK-FREE (injected fetchers).

**Goal:** Route chosen instruments to live sources (crypto spot / EOD securities) composed UNDER manual prices, with honest per-instrument provenance and fail-loud on a mapped-but-unavailable price.

## Global Constraints
- Identity `Robin DENIS <roblastar@live.fr>`, ZERO AI attribution; no backticks in commit msgs (use `-F -` heredoc).
- Work in `c:/Users/rdenis/VScode/patrimoine` (master). pytest/ruff via `.venv/Scripts/python -m ...`.
- Do NOT modify cfo/consolidate/model/allocation/tax/risk/optimizer/proposal. Extend valuation.py + sources/*; add loader + a CLI `_build_source` sweep.
- `from __future__ import annotations`, UNQUOTED annotations, ruff clean. `ruff check --fix` for import order only.
- **NO NETWORK in tests** — all fetchers are injected fakes. Read-only. Real data (sources.yaml) in git-ignored data/; only synthetic fixtures committed.
- **Error contract:** `KeyError` = unmapped (composite falls through to manual, OK); `PriceUnavailable` = mapped-but-unavailable (PROPAGATES = fail-loud). Never serve a manual price for a mapped-but-N/D instrument.

---

### Task 1: `PriceUnavailable` + `ProvenanceSource` in valuation.py
**Files:** Modify `src/patrimoine/valuation.py`; Test `tests/test_provenance.py`.

- [ ] **Failing tests** `tests/test_provenance.py`:
```python
import pytest
from patrimoine.valuation import Money, DictPriceSource, ProvenanceSource, PriceUnavailable


class _FailSource:
    def unit_price(self, instrument):
        if instrument == "BTC":
            raise PriceUnavailable("mapped but N/D")
        raise KeyError(instrument)   # unmapped


def test_provenance_records_actual_resolver():
    manual = DictPriceSource({"AAPL": Money(200.0, "USD"), "BTC": Money(1.0, "EUR")})
    live = DictPriceSource({"AAPL": Money(210.0, "USD")})
    src = ProvenanceSource([("live", live), ("manuel", manual)])
    assert src.unit_price("AAPL") == Money(210.0, "USD")   # live wins
    assert src.unit_price("BTC") == Money(1.0, "EUR")      # falls through to manual
    assert src.provenance == {"AAPL": "live", "BTC": "manuel"}


def test_mapped_but_unavailable_fails_loud():
    manual = DictPriceSource({"BTC": Money(1.0, "EUR")})
    src = ProvenanceSource([("live", _FailSource()), ("manuel", manual)])
    with pytest.raises(PriceUnavailable):     # NOT silently served the manual stale value
        src.unit_price("BTC")


def test_all_unmapped_raises_keyerror():
    src = ProvenanceSource([("manuel", DictPriceSource({}))])
    with pytest.raises(KeyError):
        src.unit_price("XYZ")
```

- [ ] **Add to `src/patrimoine/valuation.py`** (add `field` to the dataclasses import):
```python
class PriceUnavailable(Exception):
    """A mapped instrument was routed to a live source but that source could not price it.
    Distinct from KeyError (unmapped -> the composite falls through to manual): this PROPAGATES
    (fail-loud), so a mapped-but-stale value is never served as if it were fresh."""


@dataclass
class ProvenanceSource:
    children: list[tuple[str, PriceSource]]
    provenance: dict[str, str] = field(default_factory=dict)

    def unit_price(self, instrument: str) -> Money:
        for name, src in self.children:
            try:
                m = src.unit_price(instrument)
            except KeyError:
                continue          # unmapped by this child -> try the next
            self.provenance[instrument] = name
            return m
        raise KeyError(f"no source priced instrument {instrument!r}")
```
(A `PriceUnavailable` raised by a child is NOT caught here → it propagates = fail-loud.)

- [ ] `pytest tests/test_provenance.py -v` PASS, ruff clean. Commit:
```
git add src/patrimoine/valuation.py tests/test_provenance.py
git commit -F - <<'EOF'
feat: PriceUnavailable + ProvenanceSource (per-instrument resolver, fail-loud on mapped-but-N/D)
EOF
```

---

### Task 2: `sources/securities.py` — Stooq EOD close (injectable)
**Files:** Create `src/patrimoine/sources/securities.py`; Test `tests/test_securities.py`.

- [ ] **Failing tests** `tests/test_securities.py`:
```python
import pytest
from patrimoine.valuation import Money, PriceUnavailable
from patrimoine.sources.securities import StooqSecuritiesSource, StooqRoute

_OK = "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-08-10,22:00:00,190,201,189,200.5,1000000\n"


def test_parses_close_by_header():
    src = StooqSecuritiesSource({"AAPL": StooqRoute("AAPL.US", "USD")}, fetch_csv=lambda s: _OK)
    assert src.unit_price("AAPL") == Money(200.5, "USD")


def test_unmapped_raises_keyerror():
    src = StooqSecuritiesSource({}, fetch_csv=lambda s: _OK)
    with pytest.raises(KeyError):
        src.unit_price("AAPL")


def test_bad_body_fails_loud():
    for body in ("<html>rate limited</html>", "", "Symbol,Date\nAAPL.US,2026-08-10\n",
                 "Symbol,Date,Time,Open,High,Low,Close,Volume\nAAPL.US,2026-08-10,22:00,N/D,N/D,N/D,N/D,N/D\n"):
        src = StooqSecuritiesSource({"AAPL": StooqRoute("AAPL.US", "USD")}, fetch_csv=lambda s, b=body: b)
        with pytest.raises(PriceUnavailable):
            src.unit_price("AAPL")
```

- [ ] **Write `src/patrimoine/sources/securities.py`:**
```python
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..valuation import Money, PriceUnavailable


@dataclass(frozen=True)
class StooqRoute:
    symbol: str
    currency: str = "USD"


def _parse_close(text: str, symbol: str) -> float:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    if len(lines) < 2:
        raise PriceUnavailable(f"Stooq: unexpected body for {symbol!r}: {text[:80]!r}")
    header = [h.strip().lower() for h in lines[0].split(",")]
    if "close" not in header:
        raise PriceUnavailable(f"Stooq: no Close column for {symbol!r} (header {header})")
    idx = header.index("close")
    row = [c.strip() for c in lines[1].split(",")]
    if len(row) <= idx or row[idx] in ("", "N/D", "n/d"):
        raise PriceUnavailable(f"Stooq: N/D or short close for {symbol!r}")
    try:
        return float(row[idx])
    except ValueError as exc:
        raise PriceUnavailable(f"Stooq: unparseable close {row[idx]!r} for {symbol!r}") from exc


def stooq_fetch(symbol: str) -> str:
    import urllib.request

    url = f"https://stooq.com/q/l/?s={symbol}&f=sd2t2ohlcv&h&e=csv"
    with urllib.request.urlopen(url, timeout=10) as resp:  # noqa: S310  # keyless public EOD CSV
        return resp.read().decode("utf-8", errors="replace")


class StooqSecuritiesSource:
    """Last-available EOD / delayed close from Stooq's keyless CSV (NOT real-time).
    `fetch_csv` is injected so tests never hit the network."""

    def __init__(self, routes: dict[str, StooqRoute], fetch_csv: Callable[[str], str] = stooq_fetch) -> None:
        self._routes = routes
        self._fetch_csv = fetch_csv

    def unit_price(self, instrument: str) -> Money:
        route = self._routes.get(instrument)
        if route is None:
            raise KeyError(instrument)  # unmapped -> composite falls through to manual
        return Money(_parse_close(self._fetch_csv(route.symbol), route.symbol), route.currency)
```

- [ ] `pytest tests/test_securities.py -v` PASS (needs `src/patrimoine/sources/__init__.py` to already exist — it does), ruff clean. Commit:
```
git add src/patrimoine/sources/securities.py tests/test_securities.py
git commit -F - <<'EOF'
feat: Stooq securities source (EOD close, header-parsed, fail-loud on bad body)
EOF
```

---

### Task 3: `sources/crypto.py` — pinned spot source (injectable) + real quote wiring
**Files:** Modify `src/patrimoine/sources/crypto.py`; Test `tests/test_crypto_spot.py`.

- [ ] **Failing tests** `tests/test_crypto_spot.py`:
```python
import pytest
from patrimoine.valuation import Money, PriceUnavailable
from patrimoine.sources.crypto import QuantMarketDataSpotSource, SpotRoute


def test_spot_ok():
    src = QuantMarketDataSpotSource({"BTC": SpotRoute("binance", "BTC/USDT")},
                                    spot_quote=lambda v, s: Money(60000.0, "USD"))
    assert src.unit_price("BTC") == Money(60000.0, "USD")


def test_unmapped_keyerror():
    src = QuantMarketDataSpotSource({}, spot_quote=lambda v, s: Money(1.0, "USD"))
    with pytest.raises(KeyError):
        src.unit_price("BTC")


def test_no_spot_fails_loud():
    # the pinned API cannot produce a canonical spot mid -> None -> fail loud (never a perp/venue mid)
    src = QuantMarketDataSpotSource({"BTC": SpotRoute("binance", "BTC/USDT")}, spot_quote=lambda v, s: None)
    with pytest.raises(PriceUnavailable):
        src.unit_price("BTC")
```

- [ ] **Append to `src/patrimoine/sources/crypto.py`** (merge imports: add `PriceUnavailable`, `dataclass`, `SpotRoute` types):
```python
@dataclass(frozen=True)
class SpotRoute:
    venue: str
    symbol: str


class QuantMarketDataSpotSource:
    """Spot mid from a PINNED venue+symbol. `spot_quote(venue, symbol) -> Money | None` is injected.
    If the API cannot produce a canonical SPOT mid it returns None -> PriceUnavailable (fail-loud):
    we never substitute a perp / single-venue mid presented as a spot price."""

    def __init__(self, routes: dict[str, SpotRoute],
                 spot_quote: Callable[[str, str], Money | None]) -> None:
        self._routes = routes
        self._spot_quote = spot_quote

    def unit_price(self, instrument: str) -> Money:
        route = self._routes.get(instrument)
        if route is None:
            raise KeyError(instrument)
        m = self._spot_quote(route.venue, route.symbol)
        if m is None:
            raise PriceUnavailable(
                f"crypto spot unavailable for {instrument!r} ({route.venue}:{route.symbol})"
            )
        return m
```
Add `from dataclasses import dataclass` and extend the valuation import to include `PriceUnavailable`.

- [ ] **Real quote wiring (best-effort, keyless, import at build time):** add a builder that imports quant-marketdata (raising the actionable ImportError HERE if the `live` extra is missing), and returns a `spot_quote` closure. READ the installed `quant_marketdata` package to find a public spot/ticker call; if it exposes one, wire it (public keyless client, top-of-book mid); if it cannot yield a canonical spot mid, the closure returns `None` (→ fail-loud). Document that this real network path is UNVALIDATED in CI.
```python
def build_qmd_spot_quote():
    try:
        import quant_marketdata  # noqa: F401  # imported here so a missing `live` extra fails loud now
    except ImportError as exc:  # pragma: no cover  # network/extra path, not covered by CI
        raise ImportError(
            "crypto-live valuation needs the optional 'live' extra: pip install -e '.[live]'"
        ) from exc

    def spot_quote(venue: str, symbol: str):  # pragma: no cover  # real network path, not covered by CI
        # Return a Money(mid, quote_ccy) ONLY if a canonical SPOT mid is obtainable for this
        # venue+symbol via quant-marketdata's public (keyless) API; otherwise return None so the
        # caller fails loud rather than substitute a non-spot price.
        return None

    return spot_quote
```
(Leave `spot_quote` returning None until the real quant-marketdata spot API is confirmed on a live run — honest: crypto-live is UNAVAILABLE-by-default and fails loud, never fabricates a price. The implementer MAY wire a real call if `quant_marketdata` clearly exposes a public spot ticker.)

- [ ] `pytest tests/test_crypto_spot.py -v` PASS, ruff clean. Commit:
```
git add src/patrimoine/sources/crypto.py tests/test_crypto_spot.py
git commit -F - <<'EOF'
feat: pinned-spot crypto source (fail-loud if no canonical spot mid; keyless, import-at-build)
EOF
```

---

### Task 4: `load_sources` + `_build_source` + CLI sweep + e2e
**Files:** Modify `src/patrimoine/loader.py`, `src/patrimoine/cli.py`; Create `tests/fixtures/sources.yaml`; Test `tests/test_build_source.py` + `tests/test_cli.py` (append).

- [ ] **Create `tests/fixtures/sources.yaml`:**
```yaml
securities:
  AAPL: {symbol: AAPL.US, currency: USD}
crypto:
  BTC: {venue: binance, symbol: BTC/USDT}
```

- [ ] **Add `SourceRoutes` + `load_sources`.** In `src/patrimoine/loader.py` append (merge imports `from .sources.securities import StooqRoute` and `from .sources.crypto import SpotRoute`, and a small `SourceRoutes` dataclass — or define `SourceRoutes` in loader):
```python
@dataclass
class SourceRoutes:
    securities: dict[str, StooqRoute]
    crypto: dict[str, SpotRoute]


def load_sources(path: str | Path) -> SourceRoutes:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    securities = {k: StooqRoute(**v) for k, v in (raw.get("securities") or {}).items()}
    crypto = {k: SpotRoute(**v) for k, v in (raw.get("crypto") or {}).items()}
    return SourceRoutes(securities=securities, crypto=crypto)
```
(Add `from dataclasses import dataclass` to loader.py imports.)

- [ ] **Add `_build_source` in `src/patrimoine/cli.py`** (merge imports: `from .loader import ... , load_sources`; `from .valuation import ProvenanceSource, DictPriceSource, Money`; `from .sources.securities import StooqSecuritiesSource, stooq_fetch`; `from .sources.crypto import QuantMarketDataSpotSource, build_qmd_spot_quote`). Signature with injected seams for tests:
```python
def _build_source(data: Path, offline: bool, *, securities_fetch=None, crypto_quote=None):
    prices = load_prices(data / "prices.yaml")
    if offline or not (data / "sources.yaml").exists():
        return prices
    routes = load_sources(data / "sources.yaml")
    crypto = QuantMarketDataSpotSource(routes.crypto, crypto_quote or build_qmd_spot_quote())
    securities = StooqSecuritiesSource(routes.securities, securities_fetch or stooq_fetch)
    return ProvenanceSource([("crypto", crypto), ("securities", securities), ("manuel", prices)])
```

- [ ] **Sweep the 4 consolidating branches:** in each of the `consolidate` / `allocate` / `tax` / `propose` branches, replace `source = prices  # ...` (and the preceding `prices = load_prices(...)`) with `source = _build_source(data, args.offline)`. Keep everything else identical. (The `--offline` default path is byte-equivalent: `_build_source(data, True)` returns exactly `load_prices(...)`.) After a non-offline `consolidate`/etc., print the provenance if the source is a ProvenanceSource:
```python
        if isinstance(source, ProvenanceSource) and source.provenance:
            print("  provenance :", source.provenance)
```
(Add this print after the existing `_print_*` call in each swept branch, or once via a helper — keep it minimal.)

- [ ] **Failing tests.** `tests/test_build_source.py`:
```python
from pathlib import Path
from patrimoine.valuation import Money, ProvenanceSource
from patrimoine.cli import _build_source


def _data(tmp_path):
    fixtures = Path(__file__).parent / "fixtures"
    d = tmp_path / "data"; d.mkdir()
    for n in ("prices.yaml", "sources.yaml"):
        (d / n).write_text((fixtures / n).read_text(encoding="utf-8"), encoding="utf-8")
    return d


def test_offline_is_manual_only(tmp_path):
    src = _build_source(_data(tmp_path), offline=True)
    assert not isinstance(src, ProvenanceSource)     # plain manual DictPriceSource


def test_live_routes_with_injected_fetchers_no_network(tmp_path):
    src = _build_source(_data(tmp_path), offline=False,
                        securities_fetch=lambda s: "Symbol,Date,Time,Open,High,Low,Close,Volume\n"
                                                   "AAPL.US,2026-08-10,22:00,1,1,1,321.0,1\n",
                        crypto_quote=lambda v, s: Money(60000.0, "USD"))
    assert src.unit_price("AAPL") == Money(321.0, "USD")     # live securities
    assert src.unit_price("BTC") == Money(60000.0, "USD")    # live crypto spot
    assert src.unit_price("CW8").currency == "EUR"           # unmapped -> manual (from prices.yaml)
    assert src.provenance["AAPL"] == "securities" and src.provenance["BTC"] == "crypto"
```
Append to `tests/test_cli.py` — confirm the existing offline consolidate e2e still passes AND add a non-offline one with injected fetchers is NOT trivial via `main` (which builds real fetchers); so keep CLI coverage to offline + rely on test_build_source for the live seam. (Do NOT add a `main(...)`-level non-offline test that would hit the network.)

- [ ] Run FULL suite `pytest -v` (all pass, incl. every pre-existing offline e2e) + ruff clean. Commit:
```
git add src/patrimoine/loader.py src/patrimoine/cli.py tests/test_build_source.py tests/fixtures/sources.yaml
git commit -F - <<'EOF'
feat: load_sources + _build_source (composite w/ provenance) + CLI live-source sweep
EOF
```

---
## Notes
- **No network in any test** — `_build_source` takes injected fetchers; the real `stooq_fetch`/`build_qmd_spot_quote` are only used on a real non-offline run (not in CI).
- `--offline` stays byte-equivalent to today. Provenance printed only on a live run.
- crypto-live returns None → fail-loud by default until the real quant-marketdata spot API is confirmed on a live run (honest: never fabricates a spot price).
- cfo/consolidate/model/allocation/tax/risk/optimizer/proposal must NOT change.
