# Phase 3b — Dette tooling identifiée

**Auteurs** : Claude Strategist + Jean-Yves + Agent Trader
**Date d'identification** : 3 mai 2026
**Contexte** : Phase 3b module 1 (`levels.py` extension `entry_max`)
**Statut** : Palliatif actif, fix permanent planifié
**Linked IDEA** : IDEA-008

---

## 1. Contexte

Le projet utilise une architecture **repo principal + worktrees Git** pour isoler les branches de travail :

- **Repo principal** : `dev/trader-bot/`
- **Worktrees** : `dev/trader-bot.worktrees/<branch-name>/`

Ces worktrees partagent le même `.git/`, mais ont chacun un working tree distinct.

Le venv du projet (`dev/trader-bot/.venv/`) est partagé entre tous les worktrees (un seul Python environment pour le développement).

---

## 2. Symptôme observé

Pendant l'implémentation de `levels.py` extension `entry_max` :

1. Agent édite des fichiers dans `dev/trader-bot.worktrees/phase-3b-levels-entry-max/src/trader_bot/strategy/levels.py`
2. Lance `pytest` depuis ce worktree
3. **Tests verts (148/148)** alors que les éditions n'ont rien modifié au runtime testé
4. Investigation : le module chargé par pytest pointe vers `dev/trader-bot/src/trader_bot/strategy/levels.py` (repo principal), pas vers le worktree

**Conséquence matérielle** : sans investigation, la PR pouvait sortir verte sur du code non testé. Régression silencieuse possible en prod sans signal d'erreur.

---

## 3. Cause racine

Le venv contient un **editable install** :

```bash
pip install -e dev/trader-bot
```

Cet install crée un lien (typiquement via `.pth` file dans `site-packages/`) qui pointe vers `dev/trader-bot/src/`. Cette résolution est figée à l'install, **insensible au cwd** lors de l'exécution.

Quand un worktree contient le même package (parce que les worktrees partagent l'arborescence de fichiers source), Python continue de résoudre `import trader_bot.strategy.levels` vers le repo principal, ignorant complètement les éditions worktree.

Le `pytest` runner ne détecte pas le problème : il importe via le mécanisme Python standard, et le rootdir de pytest n'influence pas la résolution des imports d'un package installé.

---

## 4. Workaround actuel (palliatif)

### 4.1 Vérification systématique

Avant chaque `pytest` depuis un worktree :

```bash
python -c "import trader_bot.strategy.<module> as M; print(M.__file__)"
```

Si le path retourné contient `dev/trader-bot/src/` (sans `.worktrees/`), le pytest qui suivra testera le repo principal, pas le worktree.

### 4.2 Redirect via PYTHONPATH

```bash
PYTHONPATH=$PWD/src pytest tests/...
```

(en supposant le cwd au worktree). Force Python à prioriser le `src/` du worktree dans le `sys.path`.

### 4.3 Intégration aux briefs modules

À partir de `swing_lows.py`, chaque brief module Phase 3b inclut une section "Discipline pré-pytest" rappelant cette vérification. Coût : 3 secondes par run.

---

## 5. Fixes permanents envisagés

| Option | Description | Coût impl | Risque | Note |
|---|---|---|---|---|
| **A** | Venv per-worktree (`.venv` dans chaque worktree) | Faible | Duplication de packages (~200 MB par worktree), install plus long | **Recommandation par défaut** |
| **B** | `.pth` shim dans le venv principal qui priorise le worktree courant via cwd-based resolution | Moyen | Magie cachée, comportement Windows incertain | Élégant mais fragile |
| **C** | Remplacer editable install par layout `src/` sans `pip install -e`, avec `pyproject.toml` configuré | Moyen | Touche workflow tooling existant, pas urgent | Refactor structurel |

### 5.1 Comparaison

**Option A (recommandée)** :
- Avantages : isolation totale, comportement déterministe, pas de magie tooling
- Inconvénients : discipline d'install à chaque création de worktree, packages dupliqués
- Quand : à la première création de worktree ; les worktrees existants gardent leur état après cleanup

**Option B** :
- Trop fragile ; non retenue sauf si A se révèle ingérable

**Option C** :
- Bon investissement long terme mais hors scope Phase 3b

---

## 6. Plan d'action

### 6.1 Court terme (Phase 3b module 1 → 2)

- Workaround §4 actif sur tous les pytest worktree
- Brief de chaque module rappelle la vérification

### 6.2 Médian terme (après livraison `swing_lows.py`)

- Évaluation A vs B vs C en session dédiée
- Implémentation du fix retenu
- Mise à jour `CLAUDE.md` repo trader-bot avec procédure standardisée
- Suppression de la section "Discipline pré-pytest" dans les briefs modules suivants (devient redondant)

### 6.3 Long terme

- Si option A retenue : ajouter à la checklist Phase 4 (Live) la création d'un venv dédié pour le worktree de paper trading
- Si pattern récurrent (autre piège tooling) : refactor `dev/trader-bot/CLAUDE.md` pour inclure une section "Tooling pitfalls" générale

---

## 7. Logging du near-miss

Cet incident est référencé dans :
- `IDEAS.md` → IDEA-008
- `phase_3_handoff.md` (à enrichir en fin de Phase 3b avec retour d'expérience)
- Mémoire interne agent Trader : `worktree_pythonpath_gotcha.md`

---

## 8. Pourquoi ce document existe

Trois raisons :

1. **Mémoire institutionnelle** : la dette tooling tend à se réintroduire après changement de personnel. Documenter explicite le piège, le diagnostic, et le fix retenu.
2. **Transparence revue** : permet au stratège Claude et à Jean-Yves de comprendre pourquoi un agent Trader peut ajouter `PYTHONPATH=...` apparemment "sans raison" dans les commandes.
3. **Discipline projet** : cohérent avec la culture "design avant code" — on documente les surprises tooling au même niveau que les surprises stratégie.

---

*Document généré conjointement par Claude Strategist, Jean-Yves et l'agent Trader le 3 mai 2026. Version 1.0.*
