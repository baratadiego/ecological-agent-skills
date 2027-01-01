# Skill Taxonomy Diagram

Mermaid diagrams showing all 9 skills, their dependency relationships, and workflow memberships.

---

## Skill Dependency Graph

Arrows follow `depends_on_skills` in `skills/SKILL_INDEX.json`. Every project also ends in skill 1: provenance, decision
log and package.

```mermaid
flowchart TD

    EDF["1. ecological-data-foundation\n(download, cleaning, provenance, package)"]
    BIO["2. biostatistics-workbench\n(GLM/GLMM, tests, trends)"]
    PMB["3. predictive-modeling-best-practices\n(collinearity, spatial folds, tuning)"]
    MVU["4. model-validation-and-uncertainty\n(AUC/TSS, calibration, extrapolation)"]
    SDM["5. species-distribution-modeling\n(rasters, MaxEnt, BRT, RF, projection)"]
    OCC["6. occupancy-and-detection\n(psi/p, camera-trap histories, RAI)"]
    COM["7. community-ecology-ordination\n(NMDS, PCoA, diversity, PERMANOVA)"]
    EIA["8. ecological-impact-assessment\n(BACI, fragmentation, connectivity)"]
    PVA["9. population-viability-analysis\n(lambda, stochastic PVA, IUCN E)"]

    EDF --> BIO
    EDF --> COM
    EDF --> EIA
    PMB --> MVU
    EDF --> OCC
    EDF --> PMB
    EDF --> SDM
    PMB --> SDM
    EDF --> PVA

    classDef phase1 fill:#d0e8ff,stroke:#3a7abf,color:#000
    classDef phase2 fill:#d4f0d4,stroke:#3a8a3a,color:#000
    classDef phase3 fill:#fff2cc,stroke:#b8860b,color:#000

    class EDF,BIO,PMB phase1
    class MVU,SDM,EIA phase2
    class OCC,COM,PVA phase3
```

| Colour | Phase | Skills | Count |
|--------|-------|--------|-------|
| Blue | 1 — Foundation | 1, 2, 3 | 3 |
| Green | 2 — Modeling | 4, 5, 8 | 3 |
| Yellow | 3 — Specialist | 6, 7, 9 | 3 |

---

## Workflow Membership

```mermaid
flowchart LR

    W1["run-sdm-study"]
    W2["run-multispecies-screening"]
    W3["run-occupancy-analysis"]
    W4["run-camera-trap-occupancy"]
    W5["assess-ecological-impact"]
    W6["assess-landscape-connectivity"]
    W7["analyze-environmental-change"]
    W8["analyze-community-structure"]
    W9["run-population-viability"]
    W10["build-fire-risk-map"]
    W11["produce-technical-report"]

    S1["ecological-data-foundation"]
    S2["biostatistics-workbench"]
    S3["predictive-modeling-best-practices"]
    S4["model-validation-and-uncertainty"]
    S5["species-distribution-modeling"]
    S6["occupancy-and-detection"]
    S7["community-ecology-ordination"]
    S8["ecological-impact-assessment"]
    S9["population-viability-analysis"]

    W1 --- S1 & S3 & S4 & S5
    W2 --- S1 & S3 & S4 & S5
    W3 --- S1 & S3 & S4 & S6
    W4 --- S1 & S4 & S6
    W5 --- S1 & S2 & S4 & S8
    W6 --- S1 & S8
    W7 --- S1 & S2 & S8
    W8 --- S1 & S2 & S4 & S7
    W9 --- S1 & S9
    W10 --- S1 & S3 & S4 & S5 & S8
    W11 --- S1 & S2
```
