
# Karhutla Monitoring and Analytics

## 1. Project Overview

Karhutla Monitoring is an end-to-end data engineering project designed to monitor forest and land fire hotspots in Indonesia.

The project integrates satellite-based hotspot observations, historical weather data, and crude palm oil (CPO) prices into a centralized data warehouse and interactive analytical dashboard.

### Project Objectives

- Monitor the daily distribution of detected hotspots across 15 selected Indonesian provinces.
- Analyze historical hotspot and weather trends.
- Monitor historical crude palm oil prices.
- Investigate statistical associations between weather conditions, CPO prices, and hotspot occurrences.
- Automate data ingestion, transformation, and analytical processing.

## 2. Data Sources

| Data Source | Data Description |
|---|---|
| NASA FIRMS | Satellite-based active fire and hotspot observations |
| Open-Meteo | Historical temperature, rainfall, and relative humidity |
| Malaysian Palm Oil Board (MPOB) | Historical crude palm oil prices |

Source websites:

- NASA FIRMS: https://firms.modaps.eosdis.nasa.gov/
- Open-Meteo: https://open-meteo.com/
- MPOB: https://www.mpob.gov.my/

The historical data collection period starts on 1 January 2025, subject to source availability.

## 3. System Architecture

```mermaid
flowchart TD
    A[NASA FIRMS] --> D[Python Extraction]
    B[Open-Meteo] --> D
    C[MPOB] --> D

    D --> E[PostgreSQL Bronze Layer]
    E --> F[PostgreSQL Silver Layer]
    F --> G[PostgreSQL Gold Layer]

    G --> H[Fire Monitoring Data Mart]
    H --> I[Poisson Regression]
    I --> J[Regression Results Data Mart]

    H --> K[Metabase Dashboard]
    J --> K

    L[Apache Airflow] -. Orchestration .-> D
    L -. Orchestration .-> F
    L -. Orchestration .-> G
    L -. Orchestration .-> I
```

All core services are deployed using Docker Compose.

## 4. Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11 | Data extraction, transformation, and analysis |
| PostgreSQL 16 | Centralized data warehouse |
| Apache Airflow 2.10.5 | Workflow orchestration and scheduling |
| Docker | Application containerization |
| Docker Compose | Multi-container deployment |
| Metabase | Interactive dashboards and visualization |
| Pandas | Data processing |
| GeoPandas and Shapely | Geospatial processing |
| Statsmodels | Statistical regression analysis |
| Git and GitHub | Version control and repository management |

## 5. Data Warehouse Design

The project implements a three-layer data warehouse architecture.

### Bronze Layer

Stores source data collected from NASA FIRMS, Open-Meteo, and MPOB before analytical transformations.

### Silver Layer

Processes source data into cleaned and standardized datasets suitable for further analysis.

Processing includes:

- Data cleaning
- Data type standardization
- Geospatial processing
- Data validation
- Preparation of analytical variables

### Gold Layer

Contains analytical data marts used by the Metabase dashboard.

| Data Mart | Purpose |
|---|---|
| gold.mart_fire_monitoring | Integrated hotspot, weather, and CPO price data |
| gold.mart_regression_results | Statistical regression results |

The fire monitoring data mart uses a daily province-level granularity.

## 6. Repository Structure

```text
karhutla_monitoring/
├── dags/
│   └── karhutla_daily_batch.py
├── data/
│   └── geospatial/
├── metabase/
│   ├── cards_clean.json
│   └── dashboard_clean.json
├── notebooks/
├── scripts/
│   ├── analyze_fire.py
│   ├── backfill_firms.py
│   ├── download_boundaries.py
│   ├── extract_cpo.py
│   ├── extract_firms.py
│   ├── extract_weather.py
│   ├── transform_silver.py
│   └── setup_metabase.py
├── sql/
│   ├── 01_create_schemas.sql
│   ├── 02_create_bronze_tables.sql
│   ├── 03_create_silver_tables.sql
│   ├── 04_create_gold_tables.sql
│   ├── 05_transform_gold.sql
│   ├── 06_create_fire_coverage.sql
│   └── 07_create_regression_results.sql
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 7. Prerequisites

Before running the project, ensure that the following are installed:

- Docker Desktop or Docker Engine
- Docker Compose
- Git
- Python 3.11
- Internet connection
- NASA FIRMS MAP Key

A NASA FIRMS MAP Key can be requested at:

https://firms.modaps.eosdis.nasa.gov/api/area/

## 8. Installation and Deployment

### Step 1: Clone the Repository

```bash
git clone https://github.com/agungmarp10-debug/karhutla-monitoring.git
cd karhutla-monitoring
```

### Step 2: Configure Environment Variables

Create a `.env` file using the provided template.

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux or macOS:

```bash
cp .env.example .env
```

Configure the following variables in `.env`:

```env
POSTGRES_USER=karhutla
POSTGRES_PASSWORD=
POSTGRES_DB=karhutla_db
POSTGRES_HOST=localhost
POSTGRES_PORT=5433

NASA_FIRMS_MAP_KEY=

AIRFLOW_DB=airflow_db
AIRFLOW_ADMIN_USER=admin
AIRFLOW_ADMIN_PASSWORD=

METABASE_DB=metabase_db
METABASE_URL=http://localhost:3000
METABASE_ADMIN_EMAIL=
METABASE_ADMIN_PASSWORD=
```

Fill in all required passwords, the Metabase administrator email, and the NASA FIRMS MAP Key.

The `.env` file is excluded from version control to protect credentials.

### Step 3: Start Docker Containers

Ensure Docker is running, then execute:

```bash
docker compose up -d --build
```

Allow sufficient time for the services to initialize.

### Step 4: Access the Services

| Service | Address |
|---|---|
| Apache Airflow | http://localhost:8080 |
| Metabase | http://localhost:3000 |
| PostgreSQL | localhost:5433 |

Use the credentials configured in the `.env` file.

## 9. Data Pipeline Execution

1. Open Apache Airflow at http://localhost:8080.
2. Log in using the configured Airflow credentials.
3. Locate the Karhutla daily batch DAG.
4. Unpause the DAG.
5. Trigger the DAG manually.
6. Wait until all tasks have completed successfully.

### Pipeline Workflow

```mermaid
flowchart TD
    A[Initialize Warehouse] --> B[Extract FIRMS]
    A --> C[Extract Weather]
    A --> D[Extract CPO Prices]

    B --> E[Silver Transformation]
    C --> E
    D --> E

    E --> F[Gold Transformation]
    F --> G[Regression Analysis]
```

The pipeline is scheduled to run daily at 07:00 Asia/Jakarta time.

The first execution may take considerably longer because it includes historical data ingestion.

Subsequent executions update the warehouse with newly available data.

## 10. Metabase Dashboard Setup

After the initial Airflow DAG execution has completed successfully, install the Python dependencies required by the Metabase setup script on the host machine:

```bash
python -m pip install requests python-dotenv
```

Run the automated Metabase restoration script:

```bash
python scripts/setup_metabase.py
```

The script performs the following operations:

1. Initializes the Metabase administrator account if required.
2. Authenticates with Metabase.
3. Registers the PostgreSQL database connection.
4. Retrieves the required database metadata.
5. Registers the custom Indonesian province map.
6. Restores the saved analytical questions.
7. Restores the dashboard and province filter.

The script prints the dashboard URL upon successful completion.

Existing resources are identified by name or identifier to prevent duplicate creation during normal repeated executions.

## 11. Dashboard Features

The Karhutla Monitoring dashboard contains ten analytical visualizations:

1. Total Detected Hotspots
2. Latest Daily Hotspots
3. Latest Daily Hotspot Distribution
4. Historical CPO Price Trend
5. Historical Lagged CPO Prices
6. Regression Analysis - Hotspot Associations
7. Regression Statistical Summary
8. Historical Temperature Trends
9. Historical Rainfall Trends
10. Historical Humidity Trends

The dashboard includes an interactive province filter for hotspot and weather visualizations.

CPO price and regression visualizations remain independent of the province filter.

## 12. Analytical Methodology

The project applies Poisson regression to investigate statistical associations between detected hotspot counts and explanatory variables related to weather conditions and CPO prices.

Poisson regression is used because hotspot counts represent non-negative count data.

The analysis considers:

- Temperature
- Rainfall
- Relative humidity
- CPO prices and lagged CPO prices

Regression results are stored in the Gold layer and presented through the Metabase dashboard.

The results should be interpreted as statistical associations rather than evidence of causal relationships.

## 13. Project Limitations

- Satellite-detected hotspots do not necessarily represent confirmed forest or land fires.
- Monitoring coverage is limited to the 15 selected provinces.
- Data availability depends on external data providers.
- Weather and hotspot observations may have reporting delays.
- The custom Indonesia map requires access to an externally hosted GeoJSON file.
- Poisson regression may be affected by overdispersion, omitted variables, and spatial or temporal dependence.
- Statistical associations do not establish causality.
- Some software dependencies are not pinned to specific versions, which may affect deployment reproducibility.
- The dashboard restoration script does not automatically repair partially restored dashboards.

## 14. Stopping the Application

To stop the Docker services while preserving stored data:

```bash
docker compose down
```

Docker volumes retain the PostgreSQL, Airflow, and Metabase data for subsequent executions.

Avoid using `docker compose down -v` unless you intentionally want to delete the associated Docker volumes and their stored data.
