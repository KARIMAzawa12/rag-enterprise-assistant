# RAG Enterprise Assistant

Assistant IA qui répond aux questions sur des documents (PDF, DOCX, TXT) et cite ses sources (fichier + page).

## Architecture

```
Upload -> Extraction -> Nettoyage -> Chunking (par article)
       -> Embeddings -> ChromaDB (cosine)

Question -> Embedding -> Top-k chunks -> Prompt -> LLM -> Réponse + citations [n]
```

## Stack

- Python 3.12
- pypdf, python-docx (extraction)
- sentence-transformers `paraphrase-multilingual-MiniLM-L12-v2` (embeddings, 384 dimensions)
- ChromaDB (base vectorielle, similarité cosinus)
- Gemini API (génération)
- Streamlit (interface)

## Choix techniques

- **Chunking par article** : le découpage par taille fixe coupait les articles de loi en deux. Avec le chunking par article, "Article 7 - Droit d'accès" est remonté en 2e position (il n'apparaissait pas dans le top-10 avant).
- **Même modèle d'embedding** pour les chunks et les questions.
- **Prompt strict** : réponse uniquement à partir des extraits, citations obligatoires, phrase fixe si l'information est absente.
- **Retry et modèle de secours** : gestion des erreurs 429/500/503 de l'API.
- **Limite de tokens** : `max_output_tokens` relevé à 4096, car le "thinking" consommait le budget et tronquait les réponses.

## Installation

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copier `.env.example` en `.env` et renseigner `GEMINI_API_KEY`.

## Lancer

```bash
streamlit run app.py
```

Uploader un document dans la barre latérale, cliquer sur "Indexer les documents", puis poser une question.

Indexation en ligne de commande : `python ingest.py chemin/vers/document.pdf`

## Limites connues

- Recherche vectorielle seule : le premier résultat n'est pas toujours le plus pertinent.
- Pas de reranking ni de recherche hybride (BM25).
- Pas d'OCR : les PDF scannés ne sont pas pris en charge.
- Les tableaux des fichiers DOCX ne sont pas extraits.
- Pas d'évaluation chiffrée (Recall@k) pour le moment.

## Améliorations prévues

Recherche hybride, reranking, jeu d'évaluation avec Recall@k, OCR, Docker.