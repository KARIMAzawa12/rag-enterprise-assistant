# RAG Enterprise Assistant & Compliance Agent (Loi 09-08)

Assistant Python qui répond à des questions sur des documents avec citations (fichier + page),
et agent d'audit qui compare une politique de confidentialité à la loi marocaine 09-08.

> Outil d'aide à la vérification : ne remplace pas un avis juridique.
> Les documents de test sont fictifs.

## Ce que fait le projet

**1. Assistant RAG (`app.py`)** : questions-réponses sur des PDF/DOCX/TXT, avec les sources affichées.

**2. Compliance Agent V1 (page « Compliance Agent »)** : audit d'une politique d'entreprise sur
17 exigences de la loi. Pour chaque exigence : verdict (Conforme / Partiel / Non conforme /
Non documenté), citation exacte du document, référence d'article, recommandation. Export Word.

**3. Agent V2 (LangGraph, en ligne de commande)** : boucle audit → plan → correctifs →
**validation humaine** → document amendé → ré-audit, bornée par un nombre maximal d'itérations.

## Architecture

```
Documents → extraction par page → découpage par article de loi → embeddings (multilingue)
          → ChromaDB (métadonnées : doc_type = law | company | amended, source, page)

Pour chaque exigence : extraits de la loi + extraits de la politique
   → Gemini (verdict JSON) → vérificateur Python → score de risque

Graphe LangGraph :
  audit → plan → fix → review (interrupt) → amend → re-audit → (plan | finish)
```

## Points techniques

- **Vérificateur déterministe** (`src/agent/verifier.py`) : chaque citation doit exister dans les
  extraits récupérés et chaque article cité doit figurer dans les extraits de loi. Il prouve que la
  preuve existe, pas que le verdict est juste.
- **Scoring de risque** (`src/agent/risk.py`) : criticité (pondération indicative) × gravité du verdict.
- **Correctifs sans invention de faits** : les informations propres à l'entreprise deviennent des
  champs `[À COMPLÉTER : ...]`. Un ré-audit « Conforme » est plafonné à « Partiel » si la clause
  contient encore de tels champs.
- **Validation humaine** : le graphe s'arrête (`interrupt`) ; rien n'est approuvé sans décision explicite.
- **Robustesse API** : délai par appel, retry, modèle de secours (429/500/503/504 et erreurs réseau).
- **Cache d'audit** par hash du document et de la checklist.
- **68 tests** (`pytest`), exécutables sans clé API : le graphe est testé avec de faux outils.

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copier `.env.example` en `.env` et renseigner `GEMINI_API_KEY`, `GEMINI_MODEL`,
`GEMINI_FALLBACK_MODEL` (optionnel : `GEMINI_TIMEOUT_S`, 60 par défaut).

## Utilisation

```bash
# indexer la loi (PDF à fournir) puis une politique d'entreprise
python ingest.py law data/raw/Loi-09-08-Fr.pdf
copy samples\politique_confidentialite_fictive.txt data\raw\
python ingest.py company data/raw/politique_confidentialite_fictive.txt

streamlit run app.py                      # RAG + page Compliance Agent

# agent V2 : 1 itération, avec validation humaine dans le terminal
python run_agent.py politique_confidentialite_fictive.txt 1 --review

python -m pytest -q
```

`samples/` contient une politique fictive volontairement insuffisante (Atlas Services), utilisée pour les démonstrations.Le texte de la loi n'est pas inclus dans le dépôt.

## Limites connues

- Le routage du graphe V2 est décidé par le code, pas par un LLM : ce n'est pas encore un
  orchestrateur autonome.
- Les verdicts du LLM peuvent varier d'une exécution à l'autre et rester discutables même avec une
  citation vérifiée : la relecture humaine est nécessaire.
- Un « Conforme » après correctif signifie que le texte amendé couvre l'exigence, pas que
  l'entreprise l'applique.
- Recherche vectorielle seule (pas de reranking ni de recherche hybride).
- Pas encore d'évaluation chiffrée ; documents de test fictifs.
- Pas d'OCR (PDF scannés non pris en charge) ; tableaux DOCX non extraits.
- La checklist de 17 exigences et les pondérations de risque sont des choix de l'auteur.

## Suite prévue

Orchestrateur LLM avec garde-fous, évaluation sur plusieurs documents avec exécutions répétées,
page Streamlit pour l'agent V2.