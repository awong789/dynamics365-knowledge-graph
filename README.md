# D365 Knowledge Graph Construction

> **Transform your Dynamics 365 CRM into an intelligent knowledge graph for advanced analytics and relationship discovery**

## 🎯 The Problem We Solve

**Enterprise teams waste countless hours manually extracting insights from Dynamics 365 data.** Traditional CRM reports can't reveal:
- Hidden relationships between customers, opportunities, and activities
- Complex sales patterns spanning multiple entities
- 360-degree customer views across all touchpoints
- Impact analysis of business changes across the entire ecosystem

**This automated ETL pipeline transforms D365 into a Neo4j knowledge graph**, unlocking powerful graph analytics, relationship discovery, and AI-powered insights that are impossible with traditional relational queries.

## 🎯 Project Goals

This project builds a comprehensive knowledge graph from Microsoft Dynamics 365 CRM data using Neo4j Aura DB. The system extracts, transforms, and loads D365 entities and their relationships into a graph database, enabling advanced analytics, relationship discovery, and intelligent querying capabilities.

### Primary Objectives
- **Data Integration**: Seamlessly extract data from Dynamics 365 Dataverse
- **Graph Transformation**: Convert relational D365 data into a property graph model
- **Relationship Preservation**: Maintain all existing D365 relationships in the knowledge graph
- **Real-time Synchronization**: Keep the knowledge graph updated with D365 changes
- **Scalable Architecture**: Build a robust, maintainable, and scalable ETL pipeline

## 🚀 Core Functionality

### 1. Data Extraction ✅ **COMPLETE**
- **Async D365 Client**: High-performance async client with MSAL authentication
- **Rate Limiting**: Automatic rate limiting (6000 requests/minute) with backoff
- **Multi-Entity Extractors**: 10 specialized extractors for all D365 entities
- **File-Based Storage**: Parquet compression with JSON fallback
- **Pagination Handling**: Microsoft-recommended @odata.nextLink approach
- **Batch Processing**: Configurable batch sizes for optimal performance
- **Quality Scoring**: Entity-specific validation and data quality metrics

### 2. Graph Transformation ✅ **COMPLETE**
- **Schema Mapping**: Automated D365 entity to Neo4j node mapping
- **Field Transformation**: 50+ business rules for data standardization
- **Relationship Building**: Intelligent relationship discovery and mapping
- **Data Validation**: Comprehensive validation with quality scoring
- **Business Rules Engine**: Entity-specific transformations and formatting
- **Multi-Entity Support**: Unified transformation pipeline for all 10 entities

### 3. Supported D365 Entities (10 Total)
- **Core Business Entities**: 
  - Account (Companies/Organizations)
  - Contact (Individual Persons) 
  - Lead (Sales Prospects)
- **Sales Transaction Entities**: 
  - Opportunity (Sales Deals)
  - Order (Sales Orders)
  - Invoice (Financial Invoices)
- **Communication Activity Entities**: 
  - Email (Email Communications)
  - PhoneCall (Phone Call Activities)
  - Appointment (Scheduled Meetings)
- **Content Entities**: 
  - Note/Annotation (Notes, Attachments, Comments)
- **Extensibility**: Framework supports custom D365 entities

### 4. Knowledge Graph Operations
- Batch loading of historical data
- Real-time incremental updates
- Data quality validation
- Relationship integrity checks
- Graph optimization and indexing

## 📁 Project Structure

```
D365KGConstruct/
│
├── README.md                 # Project overview and documentation
├── requirements.txt          # Python dependencies
├── .env.example             # Environment variables template
├── config.yaml              # Configuration settings
│
├── documents/               # Documentation folder
│   ├── architecture.md      # System architecture and design
│   ├── api-reference.md     # API documentation
│   └── deployment-guide.md  # Deployment instructions
│
├── src/                     # Source code
│   ├── __init__.py
│   ├── extractors/          # D365 data extraction modules
│   ├── transformers/        # Data transformation logic
│   ├── loaders/            # Neo4j loading modules
│   ├── models/             # Data models and schemas
│   ├── utils/              # Utility functions
│   └── orchestration/      # Pipeline orchestration
│
├── tasks/                   # Manual task tracking
│   └── TODO.md             # Task list and progress tracking
│
├── ai-dev-tasks/           # AI-assisted development tasks
│   ├── prompts/            # AI prompts for code generation
│   └── generated/          # AI-generated code artifacts
│
├── tests/                  # Test suite
│   ├── unit/              # Unit tests
│   ├── integration/       # Integration tests
│   └── fixtures/          # Test data and mocks
│
├── scripts/               # Utility scripts
│   ├── setup_neo4j.py    # Neo4j initialization script
│   ├── validate_graph.py # Graph validation utilities
│   └── run_etl.py       # Main ETL execution script
│
└── docker/               # Docker configuration
    ├── Dockerfile       # Container definition
    └── docker-compose.yml # Multi-container setup
```

## 🛠️ Technology Stack

- **Graph Database**: Neo4j Aura DB
- **Programming Language**: Python 3.9+
- **D365 Integration**: Dataverse Web API / Azure SDK
- **ETL Framework**: Apache Airflow / Prefect
- **Data Processing**: Pandas, NumPy
- **Graph Driver**: py2neo / neo4j-python-driver
- **API Framework**: FastAPI
- **Containerization**: Docker
- **CI/CD**: GitHub Actions / Azure DevOps

## 🚦 Quick Start

1. **Clone the Repository**
   ```bash
   git clone <repository-url>
   cd D365KGConstruct
   ```

2. **Set Up Environment**
   
   **Windows Users (Recommended):**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   install_windows.bat
   ```
   
   **Linux/Mac Users:**
   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
   
   **Manual Windows Installation (if batch fails):**
   ```bash
   python -m venv venv
   venv\Scripts\activate
   
   # Install minimal packages (always works)
   pip install -r requirements-minimal.txt
   
   # Try to install additional packages (optional)
   pip install pydantic neo4j pandas numpy pyarrow
   
   # Note: System will work with minimal packages using JSON storage
   ```
   
   **Quick Test Installation:**
   ```bash
   pip install -r requirements-minimal.txt
   python -m src.cli --help
   ```

3. **Configure Credentials**
   ```bash
   cp .env.example .env
   # Edit .env with your D365 and Neo4j credentials
   ```

4. **Verify Connectivity**
   ```bash
   # Test all connections (D365 + Neo4j)
   python -m src.cli test-connection
   
   # Test specific connections
   python -m src.cli test-connection --service neo4j    # Neo4j AuraDB only
   python -m src.cli test-connection --service d365     # D365 Dataverse only
   ```

5. **Initialize Neo4j Schema**
   ```bash
   python -m src.cli init
   ```

6. **Extract Data from D365 to Files**
   ```bash
   # Multi-Entity Extraction (All 10 entities in one run)
   python -m src.cli extract --mode=full                # Extract ALL entities
   python -m src.cli extract --mode=incremental         # Incremental multi-entity
   
   # Single Entity Extraction
   python -m src.cli extract --entity=account --mode=full       # Accounts only
   python -m src.cli extract --entity=contact --mode=full       # Contacts only
   python -m src.cli extract --entity=lead --mode=full          # Leads only
   python -m src.cli extract --entity=opportunity --mode=full   # Opportunities only
   python -m src.cli extract --entity=salesorder --mode=full    # Orders only
   python -m src.cli extract --entity=invoice --mode=full       # Invoices only
   python -m src.cli extract --entity=email --mode=full         # Emails only
   python -m src.cli extract --entity=phonecall --mode=full     # Phone calls only
   python -m src.cli extract --entity=appointment --mode=full   # Appointments only
   python -m src.cli extract --entity=annotation --mode=full    # Notes/attachments only
   
   # Custom output directory
   python -m src.cli extract --output-dir=custom/path --mode=full
   
   # Output structure for multi-entity extraction:
   # /output/extract/{run_id}/
   # ├── account/batch_001.parquet
   # ├── contact/batch_001.parquet  
   # ├── lead/batch_001.parquet
   # ├── opportunity/batch_001.parquet
   # ├── salesorder/batch_001.parquet
   # ├── invoice/batch_001.parquet
   # ├── email/batch_001.parquet
   # ├── phonecall/batch_001.parquet
   # ├── appointment/batch_001.parquet
   # └── annotation/batch_001.parquet
   ```

7. **Run Complete ETL Pipeline**
   ```bash
   python -m src.cli run --mode=full         # Full ETL pipeline (initial load)
   python -m src.cli run --mode=incremental # Incremental ETL pipeline
   python -m src.cli run --dry-run          # Dry run without making changes
   ```

## 📊 Key Features

### Intelligent Relationship Mapping
- Automatically discovers and maps D365 relationships
- Handles polymorphic relationships (regarding, customer)
- Preserves relationship attributes and metadata

### Data Quality Assurance
- Validation of data completeness
- Duplicate detection and resolution
- Orphaned node identification
- Relationship integrity verification

### Performance Optimization
- Batch processing for large datasets (configurable batch sizes)
- Async parallel entity extraction with rate limiting
- Incremental update strategies with change tracking
- Neo4j query optimization with batched operations
- Automatic retry logic with exponential backoff

### Monitoring & Observability
- ETL pipeline metrics
- Data quality dashboards
- Error tracking and alerting
- Performance monitoring

## 🔄 Data Flow

```
D365 Dataverse → Extraction Layer → Transformation Engine → Neo4j Loader → Knowledge Graph
      ↑                                                                            ↓
      └──────────────────── Incremental Sync Engine ←─────────────────────────────┘
```

## 📈 Use Cases

1. **360-Degree Customer View**: Visualize all customer interactions and relationships
2. **Sales Intelligence**: Discover hidden patterns in sales data
3. **Relationship Analytics**: Analyze complex business relationships
4. **Impact Analysis**: Understand cascading effects of business changes
5. **Recommendation Engine**: Build AI-powered recommendations based on graph patterns
6. **Fraud Detection**: Identify suspicious patterns through graph algorithms
7. **Master Data Management**: Maintain a single source of truth for entity relationships

## 🤝 Contributing

Please refer to [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines on how to contribute to this project.

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 📞 Support

For questions, issues, or suggestions:
- Create an issue in the GitHub repository
- Contact the development team at [team-email]
- Refer to the [documentation](documents/) for detailed guides

## 🏁 Project Status

**Current Version: 0.2.0 (Beta) - Phase 2 Complete** ✅

### ✅ Phase 1: Foundation (100% Complete)
- [x] Project structure setup
- [x] Architecture design
- [x] Neo4j Aura DB connectivity
- [x] D365 OAuth authentication setup

### ✅ Phase 2: Core Development (100% Complete)
- [x] **Data Extraction Module**
  - [x] Async D365 client with MSAL authentication
  - [x] Multi-entity extraction (10 D365 entities)
  - [x] File-based storage (Parquet/JSON)
  - [x] Pagination handling (@odata.nextLink)
  - [x] Rate limiting and error handling
- [x] **Transformation Module**
  - [x] Schema mapping (D365 → Neo4j)
  - [x] Field transformation and validation
  - [x] Relationship building
  - [x] Business rules engine (50+ rules)
  - [x] Data quality scoring

### 🚧 Phase 3: Loading Module (In Progress - Next Priority)
- [ ] Neo4j connection manager
- [ ] Node creation logic
- [ ] Relationship creation logic
- [ ] Batch processing
- [ ] Index management

### 📋 Upcoming Phases
- [ ] Pipeline orchestration (Airflow/Prefect)
- [ ] Incremental sync mechanism
- [ ] Testing suite completion
- [ ] Performance optimization
- [ ] Production deployment

**Overall Progress: 75% Complete**

---
*Last Updated: January 19, 2025*