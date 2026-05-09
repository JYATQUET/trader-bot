# Project state — Phase 3b post-merge session N+2

**Dernière mise à jour** : 2026-05-09 (fin session N+2)

## HEAD et tags

- `HEAD main` (local + `origin/main`) : `44368e6` (+ commit Étape 8 NEW_HEAD_8 après ce bootstrap)
- Tag annoté actif : `v0.3.0-phase-3b-complete` → `6d2f73a`
- Repo remote : `https://github.com/JYATQUET/trader-bot.git` (privé)

## Branches

| Branche | Local | Remote | Rôle |
|---|---|---|---|
| `main` | ✅ | ✅ | branche de référence Phase 3b |
| `claude/confident-montalcini-3a1bee` | ✅ (`e987767`) | ❌ | filet local (suppression post-validation Phase 3b complète) |

## Phase courante

- **Phase 3b** : modules 1-10 livrés et intégrés, modules 11-14 à venir (runner + output + reporting + html/pdf/json reports)
- **Phase 4** (IBKR paper) : juin-juillet 2026, post-Phase 3 close + Go/No-Go

## Métriques santé

- Tests : 528 passed
- Coverage cumul : 93.5% (statement + branch)
- Ruff : All checks passed
- Modules <90% à auditer : `filters.py` (84.3%), `trade_log.py` (85.6%), `pivot.py` (87.4%), `data/providers.py` (88.0%), `score.py` (89.1%), + `utils/logging.py` (46.7%, découverte Étape 5 à intégrer scope audit)

## Working copy

- Path : `C:\Users\tanvi\Downloads\Trading Agent\dev\trader-bot\` (hors OneDrive depuis sinistre 5 mai 2026)
- venv : `.venv/` Python 3.12.3 + pip 26.1
- Editable install : `pip install -e .` actif

## Items reportés

- Audit modules <90% : N+3
- Cleanup OneDrive ancien : J+30 (≈ 9 juin 2026)
- Cleanup `.claude/worktrees/{stoic,confident,tender}/` filesystem : terminal admin Windows post J+30
- Branch protection rules + Dependabot GitHub : post-Phase 3
- GitHub Actions CI : Phase 4
- Activation connecteur GitHub MCP claude.ai : test entre N+2 et N+3
- `PROTOCOL.md` `/bridge/` détaillé : session future dédiée
