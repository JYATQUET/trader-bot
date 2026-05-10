# Brief implémentation — `backtest/output.py` (v1.0)

**Module** : `backtest/output.py`
**Phase** : 3b — module 12 (sérialisation `BacktestResult` sur disque)
**Source spec** : `docs/backtest_engine_design.md` v1.0 §8.4
**Tests cibles** : `tests/backtest/test_output.py`
**Coverage cible** : ≥ 90 %
**Dépendances code** :
- `backtest/types.py` — `BacktestResult`, `BacktestMetadata` (livrés Round 3 N+4 DEC-007, **100 % coverage**)
- `strategy/trade_log.py` — `serialize_record_jsonl`, `serialize_event_jsonl` (audit N+3 DEC-002, **91.7 % coverage**)
- `strategy/types.py` — `TradeRecord`, `TradeEvent` (existant)
- stdlib : `json`, `pathlib`, `dataclasses`
- `pyyaml` (dump config) — déjà dépendance Phase 1
**Pas de dépendance sur** : `backtest/runner.py` (callers seulement, pas reverse), aucun module Phase 4-5.
**Auteurs spec** : Claude Strategist + Jean-Yves
**Date Round 1** : 10 mai 2026 (post-DEC-007, N+5 parallèle audit runner)
**HEAD agent attendu** : `<commit ce brief>` ou plus récent

---

## 1. Objectif

Implémenter la **couche sérialisation** du backtest engine : convertir un `BacktestResult` en mémoire en 4 fichiers sur disque (JSONL + JSON + YAML), reproductibles, lisibles par les modules 13-14 reporting downstream.

**Contrats** :
1. Module **pur fonctionnel** (cohérent convention Phase 3b modules 1-10) : aucune classe, aucun état module-level mutable.
2. **Atomicité** : si écriture partielle échoue, le répertoire de sortie ne contient pas de fichiers corrompus partiels (write-temp-then-rename).
3. **Reproductibilité** : mêmes inputs → mêmes octets en sortie (sauf metadata.json qui contient `started_at`/`completed_at`/`duration_seconds` mais pas `run_id` UUID — voir §3.3).
4. **Lossless** : `BacktestResult` complet sérialisé, tous les `TradeRecord` + tous les `TradeEvent` + `BacktestMetadata` + `BacktestConfig` original.
5. Pas de calcul de métriques (Sharpe, drawdown, etc.) — réservé module 13.
6. Pas de génération de rapport (HTML/PDF) — réservé module 14.

---

## 2. API publique

```python
def serialize_result(result: BacktestResult, output_dir: Path) -> SerializeReport:
    """Serialize a BacktestResult to disk under output_dir.

    Produces 4 files (relative to output_dir):
        - records.jsonl   : one TradeRecord per line, lossless.
        - events.jsonl    : one TradeEvent per line, lossless.
        - metadata.json   : BacktestMetadata as a JSON object.
        - config.yaml     : BacktestConfig dumped as YAML (for re-run).

    Args:
        result: BacktestResult produced by run_backtest.
        output_dir: Path where the 4 files will be written. Created
            recursively if missing.

    Returns:
        SerializeReport with paths + bytes written + sha256 hashes.

    Raises:
        OSError: If output_dir cannot be created or written to.
        TypeError: If a record/event field is not JSON-serializable
            (should never happen if upstream modules respect their
            contracts — defensive guard, Bucket B/C testable).
    """
```

### 2.1 `SerializeReport` (nouveau dataclass dans `backtest/types.py`)

```python
@dataclass(frozen=True, slots=True)
class SerializeReport:
    output_dir: Path
    records_path: Path
    events_path: Path
    metadata_path: Path
    config_path: Path
    n_records: int
    n_events: int
    bytes_written: int        # somme des 4 fichiers
    records_sha256: str       # SHA256 de records.jsonl
    events_sha256: str        # SHA256 de events.jsonl
    metadata_sha256: str
    config_sha256: str
```

⚠️ **Modification autorisée** de `backtest/types.py` pour ajouter `SerializeReport`. Ce module est livré Round 3 N+4 (DEC-007) **mais hors scope audit N+5** (types.py 100 % déjà). Ajouter une dataclass ne modifie pas la logique des 4 dataclasses existantes ; le coverage reste 100 % par construction si la nouvelle dataclass est testée.

---

## 3. Algorithme

### 3.1 Sequence

```
1. mkdir -p output_dir (parents=True, exist_ok=True).
2. records.jsonl:
   - For each record in result.records:
     line = serialize_record_jsonl(record)  # from trade_log.py
     temp_file.write(line + '\n')
   - Rename temp → records.jsonl atomically.
3. events.jsonl:
   - Same loop with serialize_event_jsonl(event).
4. metadata.json:
   - asdict(result.metadata) → dict[str, Any].
   - Convert datetime → isoformat, date → isoformat.
   - json.dump indent=2 (lisibilité).
5. config.yaml:
   - asdict(result.config) → dict.
   - Convert Path → str, datetime → isoformat.
   - yaml.safe_dump indent=2 + sort_keys=False.
6. Compute SHA256 of each output file.
7. Build SerializeReport and return.
```

### 3.2 Atomicité (write-temp-then-rename)

Chaque fichier de sortie est écrit dans `output_dir/.<filename>.tmp` puis renommé atomiquement vers `output_dir/<filename>` à la fin. Si une exception interrompt le processus, le `.tmp` reste mais le fichier final n'est pas corrompu.

### 3.3 Determinism note

- `records.jsonl` et `events.jsonl` : ordre = ordre dans `result.records` / `result.events` (preservation tuple). 2 runs identiques → mêmes octets.
- `metadata.json` : contient `run_id` (uuid4) et timestamps `started_at` / `completed_at` qui changent à chaque run. **NON-déterministe par construction** ; les autres fichiers ne dépendent pas de cela.
- `config.yaml` : déterministe (config est immuable input).

---

## 4. Conventions Phase 3b

### Engagement #1 symbolique

Pas d'invention de fixtures. Tests utilisent `tmp_path` pytest + `BacktestResult` minimal construit via factories existantes (records 0/1/N, events 0/1/N).

### Engagement #2 anti-monotonicité

Conditions composées à exercer des 2 côtés :
- `output_dir` exists + writable (happy path) vs missing + permission denied (raise).
- `result.records` vide (0 trades) vs non-vide.
- `result.events` vide vs non-vide.

### Engagement #3 types exhaustifs

`SerializeReport` typé `frozen=True, slots=True`. `Path` partout (pas de `str` paths).

### Engagement #4-bis cohérence brief↔code

Trader vérifie en pre-code review (Round 2) :
- `serialize_record_jsonl` / `serialize_event_jsonl` signatures exactes dans `trade_log.py`.
- `asdict(BacktestConfig)` rendement compatible YAML (Path → str manuel ?).
- `BacktestMetadata.run_id`, `started_at`, etc. fields names.

### Engagement #6 coverage report

Rapport coverage par fichier au handoff. Cible ≥ 90 %.

---

## 5. Tests attendus

### 5.1 Test file

`tests/backtest/test_output.py` (nouveau, à créer).

### 5.2 Tests unitaires

- `test_serialize_creates_four_files` : sanity, output_dir contient 4 fichiers attendus.
- `test_serialize_records_jsonl_one_line_per_record` : lossless count.
- `test_serialize_events_jsonl_one_line_per_event` : lossless count.
- `test_serialize_empty_records_produces_empty_file` : 0 trades = `records.jsonl` vide (pas absent).
- `test_serialize_empty_events_produces_empty_file` : idem events.
- `test_metadata_json_roundtrip_via_json_loads` : metadata.json est valid JSON, et fields matchent input.
- `test_config_yaml_roundtrip_via_yaml_safe_load` : config.yaml est valid YAML, et fields matchent.
- `test_serialize_creates_output_dir_if_missing` : `mkdir parents=True`.
- `test_serialize_overwrites_existing_files` : ré-exécution OK (atomic rename).
- `test_serialize_returns_correct_sha256_for_each_file` : compute SHA256 matche `hashlib.sha256(file).hexdigest()`.
- `test_atomicity_temp_files_not_left_after_success` : pas de `.tmp` résiduel.
- `test_serialize_raises_on_unwritable_output_dir` : raise `OSError` (Bucket B/C selon plateforme — Windows permissions différentes).

### 5.3 Test integration mini-roundtrip

```python
def test_roundtrip_run_backtest_then_serialize_then_reload():
    """Mini-backtest 3 tickers / 6 mois → serialize → reload records + events
    via json.loads(jsonl), check count + first record fields."""
```

---

## 6. Open questions Round 1 (OUT-Q1..6)

### OUT-Q1 — `SerializeReport` dans `backtest/types.py` ou nouveau fichier ?

**Reco Strategist** : ajouter dans `backtest/types.py` (cohérent avec les 4 dataclasses déjà présentes, 100 % coverage maintenable).

### OUT-Q2 — Atomicité write-temp-then-rename : nécessaire ou over-engineering ?

**Reco Strategist** : OUI nécessaire. Backtest 30 min + crash partiel = catastrophe sans atomicité. Coût négligeable (4 renames atomiques).

### OUT-Q3 — Compression gzip optionnelle ?

**Reco Strategist** : NON Phase 3. records.jsonl + events.jsonl pour 5 ans = ~10-50 MB max, négligeable. Compression peut être ajoutée Phase 4-5 si besoin.

### OUT-Q4 — Format records.jsonl : 1 record/ligne JSON sans wrapping array ?

**Reco Strategist** : OUI, JSONL strict (1 JSON object per line, no comma, no array brackets). Cohérent `trade_log.py` `serialize_record_jsonl` audit N+3 DEC-002.

### OUT-Q5 — `events.jsonl` : tous les events ou filtrés par level ?

**Reco Strategist** : **TOUS** (lossless). Le filtrage par level est responsabilité du consumer (module 14). Cohérent DEC-007 lock L1 (BacktestResult.events lossless).

### OUT-Q6 — `config.yaml` : dump le `BacktestConfig` complet ou seulement la partie strategique ?

**Reco Strategist** : **complet** (BacktestConfig + reference aux paths). Permet re-run exact via `BacktestConfig(**yaml.safe_load(config.yaml))`. Si re-run cross-machine, `output_dir` Path à adapter (acceptable).

---

## 7. Pre-flight Round 2

Trader doit en Round 2 :

1. Confirmer HEAD = `<commit ce brief>`.
2. Grep #4-bis impératif :
   - `serialize_record_jsonl` / `serialize_event_jsonl` dans `trade_log.py` ✓ existe (audit N+3 DEC-002).
   - `BacktestResult`, `BacktestMetadata`, `BacktestConfig` dans `backtest/types.py` ✓ existe (Round 3 N+4 DEC-007).
   - `asdict(BacktestConfig)` rend `Path` comme `Path` (à coercer manuellement en str pour YAML).
3. Répondre aux 6 OUT-Q1..6.
4. Estimer effort (S/M/L + heures cible).
5. Signaler tout écart entre design v1.0 et réalité.

Format Round 2 : identique brief runner Round 2 (cf. `bridge/inbox-strategist.md` entrée Étape N+4 Round 2).

---

## 8. Livrable Round 3

### Code

- `src/trader_bot/backtest/output.py` (~150-250 lignes attendues).
- `src/trader_bot/backtest/types.py` extension (+ `SerializeReport` dataclass, ~15 lignes ajoutées).

### Tests

- `tests/backtest/test_output.py` (~250-400 lignes, ~12-15 tests).
- Coverage ≥ 90 % combiné sur `output.py` + `types.py` extension.

### Bridge

Append `bridge/inbox-strategist.md` avec verdict Round 3 + métriques.

### Commits (2 séparés)

```
feat(backtest): add SerializeReport dataclass to types
feat(backtest): implement output.py serialize_result
test(backtest): cover output bucket B+C branches
```

(3 commits si tests séparés du feature, comme convention runner Round 3.)

---

## 9. Interdits stricts

- ❌ Modifier les 4 dataclasses existantes de `backtest/types.py`
  (`BacktestConfig`, `BacktestMetadata`, `BacktestResult`, `Trade`)
  ; uniquement **ajout** de `SerializeReport`.
- ❌ Modifier `src/trader_bot/strategy/trade_log.py` (audit N+3
  DEC-002 verrouille).
- ❌ Modifier `src/trader_bot/backtest/runner.py` (audit N+5 prévu
  séparément).
- ❌ Implémenter calculs de métriques (module 13 futur).
- ❌ Implémenter format de rapport HTML/PDF (module 14 futur).
- ❌ Inventer fixtures non documentées.
- ❌ `git push` sans validation Jean-Yves (charte autonomie §4.3).
- ❌ Toute opération destructive Git (GF-1).

---

## 10. Engagements applicables

- **#1** Briefs symboliques.
- **#2** Anti-monotonicité — atomicité, conditions composées (output_dir
  existe / non, records vides / non, etc.).
- **#3** Types exhaustifs — `Path`, `int`, `str` SHA256, `frozen+slots`.
- **#4-bis** Cohérence brief↔code — grep impératif Round 2 sur les
  signatures `serialize_*` de trade_log.py.
- **#6** Coverage report par fichier au handoff.

---

## 11. Format Round 2 attendu

```
=== Round 2 — Pre-code review brief_backtest_output_v1_0.md ===

§1 HEAD pré-code : <hash>
§2 Pre-flight grep #4-bis : <signatures serialize_* + types existants>
§3 Réponses OUT-Q1..6 : <agree / contre-prop / question>
§4 API à étendre : <list>
§5 Effort estimé : <S/M/L + heures>
§6 Écarts design↔réalité : <0 ou liste>
§7 Verdict : READY / BLOQUÉ / RFC
```

---

*Brief implémentation `backtest/output.py` v1.0 rédigé par Claude
Strategist en parallèle audit N+5 runner (post-DEC-007), session
N+5-bis, 10 mai 2026. Module 12/14. Discipline non-overlap maintenue.*
