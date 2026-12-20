# System Architecture

```mermaid
flowchart TD
 A[Source datasets] --> B[Raw source registry]
 B --> C[Integrity and schema validation]
 C --> D[Standardised data]
 D --> E[Analytics and feature layer]
 E --> F[Cricket statistics and tactical services]
 E --> G[ML training and evaluation]
 H[Video and image data] --> I[CV preprocessing and annotations]
 I --> J[CV models]
 G --> K[Model registry]
 J --> K
 F --> L[Versioned API]
 K --> M[Inference services]
 M --> L
 L --> N[Dark responsive web app]
```

## Layers
1. **Sources:** preserve original archives; record source, version, checksum, licence and path.
2. **Validation:** inspect file types, schemas, identifiers, duplicates, missing values and annotation integrity.
3. **Standardisation:** create canonical match, innings, delivery, player, team and venue records while retaining source lineage.
4. **Analytics:** implement documented descriptive cricket metrics before ML.
5. **ML/CV:** train only after labels, splits, licences and leakage risks are checked.
6. **Application:** expose results through versioned APIs; frontend must not read raw datasets directly.

## Non-functional requirements
Traceable metrics, reproducible jobs, versioned schemas, logging, privacy for practice records, secure secrets, responsive accessible UI and licence review before publication.

## Open decisions
Cloud provider and budget, frontend hosting, video storage, authentication, GPU/compute budget and whether licensed live feeds are ever in scope. Initial scope is historical IPL data.
