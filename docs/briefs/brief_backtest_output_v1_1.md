# Brief implémentation — `backtest/output.py` (v1.1 — lock)

**Module** : `backtest/output.py`
**Phase** : 3b — module 12
**Source spec** : `brief_backtest_output_v1_0.md` + ce v1.1 (deltas only)
**Round 2 (Trader)** : `bridge/inbox-strategist.md` entrée Round 2 (commit `6340037`, verdict **RFC** — 2 écarts brief↔réalité détectés)
**Date lock v1.1** : 10 mai 2026

---

## 1. Objet du v1.1

Round 2 Trader a livré verdict **RFC** (Request For Clarification) avec :
- 5/6 OUT-Q1..6 AGREE strict.
- 1 contre-proposition (OUT-Q6 implémentation).
- **2 écarts brief↔réalité bloquants** identifiés par grep #4-bis :
  - `BacktestResult.config` n'existe pas (fields réels = `(records, events, metadata)`).
  - `BacktestConfig` est **Pydantic BaseModel**, pas un dataclass — `asdict(config)` raise.

Le présent v1.1 est un **lock** : ne réécrit pas v1.0, liste les
décisions arbitrées par Strategist + corrections. v1.0 reste la
spécification opérationnelle complète, modifiée par les locks ci-dessous.

---

## 2. Lock decisions L1–L3

### L1 — Signature `serialize_result` étendue : `(result, config, output_dir)`

**v1.0** §2 disait : `serialize_result(result: BacktestResult, output_dir: Path) -> SerializeReport`.

**Réalité grep #4-bis Round 2** : `BacktestResult` (livré Round 3 N+4, commit `3bfb0f2`) a uniquement les champs `(records, events, metadata)`. Pas de `config`. L'interdit §9 v1.0 verrouille les 4 dataclasses existantes (`BacktestConfig`, `BacktestMetadata`, `BacktestResult`, `Trade`) — **on NE PEUT PAS ajouter un champ `config` à `BacktestResult`**.

**v1.1 lock** : **API étendue à 3 arguments** :

```python
def serialize_result(
    result: BacktestResult,
    config: BacktestConfig,
    output_dir: Path,
) -> SerializeReport: ...
```

**Justification** :
- Cohérent avec l'interdit §9 v1.0 (pas de modif `BacktestResult`).
- Sépare proprement « état produit par le run » (`result`) de « inputs du run » (`config`). Convention clean architecture.
- Callers du runtime (e.g. `run_backtest` lui-même) ont déjà les deux en main au moment de l'appel.

**Impact tests** : tous les tests `test_output.py` instancient `BacktestConfig` minimal + `BacktestResult` minimal + passent les deux à `serialize_result`. Fixtures déjà disponibles via les tests `tests/backtest/test_runner.py`.

### L2 — Pydantic dump : `config.model_dump(mode='json')`

**v1.0** §3.1 step 5 disait : `asdict(result.config) → dict`.

**Réalité grep #4-bis Round 2** : `BacktestConfig` est **Pydantic v2 BaseModel** (cohérent convention Phase 3b modules 1-10 où `StrategyConfig`/`PortfolioConfig`/etc. sont Pydantic). `asdict()` raise `TypeError` sur Pydantic.

**v1.1 lock** : utiliser `config.model_dump(mode='json')` :

```python
config_dict = config.model_dump(mode='json')
# Path → str automatique
# datetime → isoformat string automatique
# date → isoformat string automatique
yaml.safe_dump(config_dict, ..., sort_keys=False)
```

**Justification** :
- API Pydantic v2 standard.
- `mode='json'` coerce automatiquement `Path` / `datetime` / `date` / `Enum` en types JSON-natifs sérialisables YAML.
- Pas besoin de coerce manuel (économie 5-10 lignes de helpers).
- Cohérent convention modules 1-10 (`*.model_dump()` partout).

### L3 — `SerializeReport` ajouté à `backtest/types.py` autorisé

**v1.0** OUT-Q1 reco Strategist : ajouter `SerializeReport` dataclass dans `backtest/types.py`.

**v1.1 lock confirmation** : **OUI**, `SerializeReport` ajouté comme **5ème dataclass** dans `backtest/types.py`. Ce n'est pas une modification des 4 dataclasses existantes — c'est un ajout. Cohérent §9 v1.0 (interdit modif `Trade.current_regime` Round 4 a établi le pattern « ajout autorisé », pas modif).

**Spec exacte** :

```python
from pathlib import Path

@dataclass(frozen=True, slots=True)
class SerializeReport:
    """Report returned by output.serialize_result with paths + hashes."""

    output_dir: Path
    records_path: Path
    events_path: Path
    metadata_path: Path
    config_path: Path
    n_records: int
    n_events: int
    bytes_written: int       # somme des 4 fichiers
    records_sha256: str
    events_sha256: str
    metadata_sha256: str
    config_sha256: str
```

**Tests `backtest/types.py`** : couverture étendue (1-2 tests sanity pour SerializeReport — instanciation + immutabilité). Le module `types.py` reste à 100 % par construction.

---

## 3. Confirmations OUT-Q1–Q6 finales (post-Round 2)

Toutes lockées AGREE Strategist :

| OUT-Q | Décision lockée | Statut |
|---|---|---|
| Q1 | `SerializeReport` dans `backtest/types.py` (lock L3) | ✅ AGREE |
| Q2 | Atomicité write-temp-then-rename | ✅ AGREE |
| Q3 | Pas de compression Phase 3 | ✅ AGREE |
| Q4 | JSONL strict (1 record/event par ligne) | ✅ AGREE |
| Q5 | `events.jsonl` lossless (pas de filtrage par level) | ✅ AGREE |
| Q6 | `config.yaml` complet via `model_dump(mode='json')` (lock L2) | ✅ AGREE (contre-prop accepté) |

---

## 4. Round 3 — Implémentation autorisée

### Livrables Round 3

1. **Code** :
   - `src/trader_bot/backtest/output.py` (~150-250 lignes attendues).
   - `src/trader_bot/backtest/types.py` extension `SerializeReport` (~15 lignes).
2. **Tests** :
   - `tests/backtest/test_output.py` (~250-400 lignes, ~12-15 tests).
   - Optionnel : 1-2 tests sanity `SerializeReport` dans tests existants ou nouveau test_types_extension.
   - Coverage ≥ 90 % combiné sur `output.py` ; `types.py` reste 100 % par construction.
3. **Bridge** :
   - Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques.
4. **Commits** (3 séparés conformes convention) :
   - `feat(backtest): add SerializeReport dataclass to types`
   - `feat(backtest): implement output.py serialize_result`
   - `test(backtest): cover output bucket B+C branches`

### Format rapport Round 3 attendu

```
=== Round 3 — Implementation output.py v1.1 livré ===

Coverage:
  backtest/output.py: __ %
  backtest/types.py: __ % (cible 100 %)
Tests: __ passed / __ failed
Suite cumul: 637 → __
Ruff: All checks passed / ECHEC
Commits: <3 hashes>

Locks v1.1 acquittés :
  L1 signature serialize_result(result, config, output_dir): ✅
  L2 config.model_dump(mode='json'): ✅
  L3 SerializeReport ajouté types.py: ✅

Vigilance Bucket A potentiel : NON DETECTE / DETECTE (escalation)
Verdict: ACCEPTANCE READY / WORK REQUIRED / BLOQUÉ
```

### Garde-fous Round 3 (rappels v1.0 §9)

- ❌ Modifier les 4 dataclasses existantes de `backtest/types.py`
  (`BacktestConfig`, `BacktestMetadata`, `BacktestResult`, `Trade`).
  Uniquement **ajout** de `SerializeReport` (lock L3).
- ❌ Modifier `src/trader_bot/strategy/trade_log.py` (audit N+3 DEC-002).
- ❌ Modifier `src/trader_bot/backtest/runner.py` (audit N+5/N+6-bis DEC-012).
- ❌ Implémenter calculs métriques (module 13 futur).
- ❌ Implémenter format de rapport HTML/PDF (module 14 futur).
- ❌ Inventer fixtures non documentées (engagement #1).
- ❌ `git push` sans validation Jean-Yves (GF-1, charte §4.3).

---

## 5. Note méta — engagement #4-bis Round 2 validation

Round 2 Trader a détecté **2 vrais écarts brief↔réalité** par grep
exhaustif des signatures de l'API surface (BacktestResult fields,
type réel de BacktestConfig). Sans cette vigilance, Round 3 aurait :
1. Crashé sur `result.config` (AttributeError).
2. Crashé sur `asdict(BacktestConfig_pydantic)` (TypeError).

C'est **exactement le rôle de l'engagement #4-bis** : empêcher
l'implémentation de chemins basés sur un mental-model erroné du
Strategist. Pattern Trader éprouvé sur 9 cycles consécutifs (6 audits
N+3 + module 11 runner Round 2/Round 4/5/6 + N+6-bis + ici module 12
Round 2). **Engagement bidirectionnel fonctionne empiriquement.**

---

*Brief lock v1.1 rédigé par Claude Strategist en arbitrage Round 2
Trader le 10 mai 2026. v1.1 = deltas L1-L3 ; v1.0 reste spec
opérationnelle modifiée par ces locks.*
