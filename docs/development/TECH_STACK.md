# Technology Stack

| Layer | Proposed choice | Reason |
|---|---|---|
| Language | Python | Data and ML ecosystem |
| Processing | Pandas, NumPy, PyArrow | Tabular and Parquet workflows |
| Backend | FastAPI | Typed Python APIs |
| Database | PostgreSQL | Relational application data |
| Analytics storage | Parquet | Columnar analytical tables |
| ML | scikit-learn, PyTorch | Baselines and deep learning |
| Computer vision | OpenCV | Image/video processing |
| Frontend | React + TypeScript | Interactive web interface |
| Testing | pytest and frontend test tools | Repeatable checks |
| Packaging | Python venv initially; Docker later | Reproducible environment |

Do not install all packages at once. Begin with a small data environment. Add video/CV dependencies only after data validation. Choose cloud hosting after budget, storage and compute needs are known.

Before selecting model sizes, record CPU, RAM, GPU/VRAM, free disk, internet limits and cloud budget. Keep secrets in `.env`, excluded from Git.
