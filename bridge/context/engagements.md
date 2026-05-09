# Engagements stratège actifs

> Engagements cumulés cristallisés en cours de Phase 3b. Chaque session vérifie le respect.
> Référence canonique : `CLAUDE.md` racine repo (sections engagements).

---

## #1 — Briefs symboliques

Pas d'invention de fixtures, comportements, IDEAs, fichiers, branches non documentés. Si un élément manque, le signaler en pre-flight, ne pas inventer.

## #2 — Anti-monotonicité

Vérifier l'indépendance des conditions composées (AND/OR sur même métrique avec params différents). Origine : IDEA-009 HYPER_CLIMAX rectification, où `amp_R(2)` était monotone vs `amp_R(3)` causant branche dead.

## #3 — Types exhaustifs

Si un type est sous-spécifié (Optional manquant, Literal incomplet), signaler. Ne pas corriger sans validation.

## #4 — Cohérence brief

Chaque cycle pre-code vérifie cohérence interne du brief avant implémentation.

## #4-bis — Cohérence brief↔code

Tout écart entre brief et réalité d'exécution doit être signalé en début de rapport AVANT autre action. Multiples acquittements en N+1 et N+2 (pre-flight Étape 6 STOP, écarts diff anticipés, etc.).

## #6 — Coverage report par module au handoff

À compter du module 11 : rapport coverage par fichier livré obligatoire au handoff. Acceptance bloquée si module <90% sans justification de branches défensives.

## #7 — Protocole bridge respecté (à activer)

À activer post-validation niveau 1 du `/bridge/` (probablement après 2-3 sessions d'usage). Cf. `bridge/PROTOCOL.md` §7.

---

*Skeleton bootstrap — co-rédigé Claude Strategist + Jean-Yves, session N+2, 9 mai 2026.*
