# Template — report trader → strategist

> Squelette pour rédiger un report trader → strategist. Suit la structure §N du brief (mirror).

```markdown
# Étape Y — <titre court> livrée

## §1 Pre-flight 4 checks

| # | Check | Réel | Verdict |
|---|---|---|---|
| 1 | branch | <réel> | ✅/❌ |
| 2 | status | <réel> | ✅/❌ |
| 3 | HEAD | <réel> | ✅/❌ |
| 4 | <spec> | <réel> | ✅/❌ |

## §2 <action 1>

<commande exécutée + sortie capturée>

## §N État working tree final

```
$ git status --short
<...>

$ git rev-parse HEAD
<NEW_HASH>
```

## §N+1 Pre-code-review #4-bis

| Item | Statut |
|---|---|
| <item 1> | ✅/❌ |
| <item 2> | ✅/❌ |

**Écarts brief↔code consignés** (le cas échéant) : <description>

---

🟢 **Étape Y livrée** ou 🛑 **STOP escalation** : <raison>.

| Indicateur | Valeur |
|---|---|
| HEAD | <hash> |
| <métrique> | <valeur> |

STOP — en attente <prochaine étape attendue>.
```
