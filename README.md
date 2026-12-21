
GIS and Machine Learning Based Land Parcel Valuation System

A GIS-Based Spatial Decision Support System for Land Valuation

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25457880.svg)](https://doi.org/10.5281/zenodo.25457880)

CME434 - Geographic Information Systems
Karabük University

About the Project

This project explores the use of Geographic Information Systems (GIS), spatial analysis, environmental data, and machine learning techniques for land parcel valuation.

The main objective is to combine geographic information, environmental characteristics, and machine learning models to investigate land value patterns and support spatial decision-making.

Study Area: Gölbaşı, Ankara, Türkiye.

Project Objectives

Collect and prepare land-related data.

Process and validate geographic datasets.

Analyze spatial relationships between land characteristics and value.

Extract environmental and accessibility-related features.

Apply spatial statistical methods.

Develop and evaluate machine learning models.

Interpret model behavior using explainability techniques.

Present results through an interactive WebGIS interface.

System Workflow

Data collection and preparation

Geographic data processing

Coordinate validation and spatial matching

Environmental feature extraction

Spatial statistical analysis

Machine learning model development

Model evaluation and comparison

Explainability analysis

WebGIS-based decision support

Technology Stack

Category

Technologies

Programming Language

Python

GIS Processing

GeoPandas

Spatial Visualization

Folium

WebGIS

Streamlit, Streamlit-Folium

Data Processing

Pandas, NumPy

Machine Learning

Scikit-learn, XGBoost, LightGBM

Model Explainability

SHAP

Spatial Statistics

PySAL / ESDA

Data Formats

CSV, GeoPackage, GeoJSON, SQLite

The table describes technologies used across the broader project. Not all listed technologies are required to run the public demo.

Public WebGIS Demonstration

Live Application:
https://nexus-gis-land-valuation.streamlit.app/

A public demonstration application is available online.

Demo Features

Interactive map visualization

Neighborhood filtering

Zoning category filtering

Land area filtering

Summary statistics

Synthetic dataset export

Data Notice: The public demo uses 100 synthetic records. Displayed locations and values are illustrative. They do not represent real property listings, cadastral parcels, market prices, or machine learning predictions.

The public demonstration is independent of the original research dataset.

Running the Public Demo

Requirements

Python (compatible with the demo dependencies)

pip

1. Clone the repository

git clone https://github.com/Phoenix1816/GIS-Based-Land-Valuation-System.git
cd GIS-Based-Land-Valuation-System

2. Create a virtual environment

Windows PowerShell:

python -m venv .venv
.\.venv\Scripts\Activate.ps1

3. Install dependencies

pip install -r workspace/webgis_demo/requirements.txt

4. Start the application

python -m streamlit run workspace/webgis_demo/app.py

The application will be available at:

http://localhost:8501

Repository Structure

GIS_PROJECT/
├── README.md
├── .gitignore
├── outputs/
│   ├── maps/
│   └── public/
│       ├── model_artifacts/
│       └── model_results/
└── workspace/
    ├── python/
    ├── webgis/
    └── webgis_demo/
        ├── app.py
        ├── requirements.txt
        └── demo_data/

Private datasets and intermediate analysis outputs are excluded from the public repository.

Data Privacy and Reproducibility

The public repository is designed to avoid exposing private or sensitive project data.

The following materials are intentionally excluded:

Original property listing databases

Listing URLs and identifiers

Seller names and contact information

Private cadastral and parcel datasets

Sensitive spatial analysis outputs

Local environment configuration files

Credentials and API keys

The public WebGIS demonstration is independent of the original private datasets.

Academic Information

Course: CME434 - Geographic Information Systems
Institution: Karabük University
Study Area: Gölbaşı, Ankara, Türkiye

Project Team

Muhammed Çağrı Karakaya

Mustafa Furkan Ekşi

Project Supervisor

Dr. Öğ. Üyesi Sohaib K. M. Abujayyab

Project Status

The project includes geographic data preparation, environmental feature extraction, spatial statistical analysis, machine learning experiments, and a separate synthetic-data WebGIS demonstration.

Development and documentation are ongoing.

Research Archive

The project is archived on Zenodo.

DOI: https://doi.org/10.5281/zenodo.25457880

Disclaimer

This project is developed for academic and educational purposes.

The system is a research prototype intended to support spatial analysis and decision-making. It does not provide official property valuation, legally binding appraisal results, or investment advice.
