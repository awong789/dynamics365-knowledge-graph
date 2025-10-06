# D365 Knowledge Graph Construction

> **Automated ETL pipeline that extracts Dynamics 365 data and loads it into Neo4j for powerful relationship analytics**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Status: Beta](https://img.shields.io/badge/status-beta-orange.svg)]()

## 💡 What Is This?

Ever wished you could answer questions like:
- "Show me all accounts connected to my top opportunity through emails and meetings"
- "Which high-value customers haven't been contacted in 30 days?"
- "Find all opportunities influenced by a specific contact across multiple accounts"

**These insights are buried in your Dynamics 365 data, but traditional reports can't find them.**

This tool automatically extracts your D365 data and transforms it into a **visual relationship map** in Neo4j, making complex patterns and hidden connections instantly discoverable.

## 🎯 Who Is This For?

- **D365 Administrators** frustrated by limited reporting capabilities
- **Data Analysts** who need to discover hidden patterns in CRM data
- **Python Developers** building custom analytics on top of D365
- **Business Intelligence Teams** already using Neo4j or graph databases
- **Sales Operations Teams** wanting deeper insight into customer relationships

**Not sure if this is for you?** If you've ever spent hours creating complex D365 reports or wished you could "see" how your customers, opportunities, and activities connect, this tool is worth trying.

## 🚀 What You Get

### Traditional D365 Reporting vs. Knowledge Graph Analytics

| Question | D365 Reports | Knowledge Graph |
|----------|--------------|-----------------|
| "Find all contacts at Account X" | ✅ Easy | ✅ Easy |
| "Show accounts with no activity in 30 days" | ✅ Possible with views | ✅ Simple query |
| "Find opportunities influenced by Contact Y across multiple accounts" | ❌ Very difficult | ✅ One query |
| "Map all relationships between top 10 accounts" | ❌ Nearly impossible | ✅ Visual in seconds |
| "Discover hidden patterns in customer interactions" | ❌ Manual analysis required | ✅ Automated |

### What This Pipeline Does

```
Dynamics 365 → Extract → Transform → Neo4j Graph Database
     ↓            ↓           ↓              ↓
  Accounts    OAuth 2.0   Business      Powerful
  Contacts    API Calls   Rules &      Relationship
  Leads       Async       Validation    Queries &
  Activities  Processing  Mapping       Analytics
```

**In Simple Terms:**
1. Connects to your D365 instance securely
2. Pulls data from 10+ entity types (Accounts, Contacts, Opportunities, Activities, etc.)
3. Transforms it into a graph structure
4. Loads it into Neo4j where you can query and visualize relationships

## 🎯 Core Capabilities

### What's Included (75% Complete - Beta)
- ✅ **Secure D365 Connection**: OAuth 2.0 authentication with automatic token refresh
- ✅ **10 Entity Types**: Accounts, Contacts, Leads, Opportunities, Orders, Invoices, Emails, Calls, Appointments, Notes
- ✅ **Smart Extraction**: Async processing with rate limiting and error handling
- ✅ **Data Quality**: 50+ business rules validate and standardize your data
- ✅ **Relationship Mapping**: Automatically discovers and preserves connections between entities
- ✅ **Batch & Incremental**: Full historical loads or real-time updates
- ✅ **Easy Setup**: Works on Windows, Mac, and Linux with simple configuration

### What's Coming Soon (Phase 3 - Planned)
- ⏳ **Neo4j Loading**: Complete the final step to load transformed data into Neo4j
- ⏳ **Sample Queries**: Pre-built queries for common business questions
- ⏳ **Visualization Guide**: How to visualize your data in Neo4j Browser
- ⏳ **Performance Benchmarks**: Speed and capacity testing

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

## ⚡ Quick Start (5 Minutes)

### Prerequisites

Before you begin, you'll need:
- **Python 3.10 or higher** ([Download](https://www.python.org/downloads/))
- **Dynamics 365 Access**:
  - Your D365 instance URL (e.g., `https://yourorg.crm.dynamics.com`)
  - OAuth 2.0 credentials (Client ID, Client Secret, Tenant ID)
  - [How to get D365 credentials](https://learn.microsoft.com/en-us/power-apps/developer/data-platform/authenticate-oauth)
- **Neo4j Database** (Optional for Phase 3):
  - Free account at [Neo4j Aura](https://neo4j.com/cloud/aura/)

**Don't have Neo4j yet?** That's okay! You can still extract and transform data. Neo4j is only needed for the final loading step.

### Installation

**1. Clone the Repository**
```bash
git clone https://github.com/awong789/dynamics365-knowledge-graph.git
cd dynamics365-knowledge-graph
```

**2. Set Up Python Environment**

<details>
<summary><b>Windows Users</b> (Click to expand)</summary>

```bash
# Create virtual environment
python -m venv venv
venv\Scripts\activate

# Quick install (recommended)
install_windows.bat

# OR manual install
pip install -r requirements-minimal.txt
```
</details>

<details>
<summary><b>Mac/Linux Users</b> (Click to expand)</summary>

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```
</details>

**3. Configure Your Credentials**

```bash
# Copy the example configuration
cp .env.example .env

# Edit .env with your credentials
# You'll need:
#   - D365_URL (your Dynamics 365 instance URL)
#   - D365_CLIENT_ID (from Azure AD app registration)
#   - D365_CLIENT_SECRET (from Azure AD app registration)
#   - D365_AUTHORITY (your Azure AD tenant)
```

**4. Test Your Connection**

```bash
# Verify D365 connection
python -m src.cli test-connection --service d365

# You should see: ✔ Successfully connected to D365!
```

**5. Extract Your First Data**

```bash
# Extract accounts from your D365 instance
python -m src.cli extract --entity=account --mode=full

# You should see:
# ✔ Connected to D365
# ✔ Extracting accounts...
# ✔ Saved 150 accounts to output/extract/account/
```

**🎉 Congratulations!** You just extracted your first D365 data. The data is now saved as files in the `output/` directory.

### What's Next?

**For Current Version (Beta):**
- Extract other entities: `contact`, `lead`, `opportunity`, `salesorder`, etc.
- Transform the data: `python -m src.cli transform`
- View the extracted data in the `output/` folder

**Coming in Phase 3:**
- Load data into Neo4j
- Run graph queries to discover relationships
- Visualize your data as a knowledge graph

### All Extraction Commands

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

## ❓ Frequently Asked Questions

<details>
<summary><b>Do I need to know graph databases to use this?</b></summary>

No! This tool handles the complexity of converting your D365 data into a graph format. You can start by just extracting and exploring your data. Learning Neo4j and graph queries can come later.
</details>

<details>
<summary><b>Will this work with my D365 customizations?</b></summary>

The current version supports standard D365 entities. Custom entities can be added by extending the configuration in `config.yaml`. We're working on automatic custom entity discovery.
</details>

<details>
<summary><b>How much does this cost to run?</b></summary>

- **This tool**: Free and open source (MIT License)
- **D365 Access**: You need existing D365 access (uses your current license)
- **Neo4j**: Free tier available on [Neo4j Aura](https://neo4j.com/cloud/aura/) (good for testing)
- **Hosting**: Can run on your laptop or a cloud VM
</details>

<details>
<summary><b>How long does extraction take?</b></summary>

Depends on your data volume:
- 1,000 records: ~1-2 minutes
- 10,000 records: ~10-15 minutes
- 100,000 records: ~1-2 hours

The tool uses async processing and batching to maximize speed while respecting D365 API rate limits.
</details>

<details>
<summary><b>Can I use this in production?</b></summary>

The extraction and transformation modules are stable (Phase 2 complete). The Neo4j loading module (Phase 3) is in development. Test thoroughly before using in production.
</details>

<details>
<summary><b>What permissions do I need in D365?</b></summary>

You need:
- Read access to the entities you want to extract
- Azure AD app registration with API permissions for Dynamics CRM
- Client credentials (Client ID, Client Secret, Tenant ID)

See the [Microsoft documentation](https://learn.microsoft.com/en-us/power-apps/developer/data-platform/authenticate-oauth) for setup details.
</details>

<details>
<summary><b>Can I contribute to this project?</b></summary>

Yes! We welcome contributions. See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines. Good first issues will be labeled in the Issues tab.
</details>

## 🤝 Contributing

We'd love your help making this tool better! Whether you're:
- Fixing bugs
- Adding new features
- Improving documentation
- Sharing feedback

Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

**Ways to contribute:**
- ⭐ Star this repo if you find it useful
- 🐛 Report bugs by creating an issue
- 💡 Suggest features in the Issues tab
- 📖 Improve documentation
- 🔧 Submit pull requests

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 📞 Support & Community

**Need Help?**
- 📖 Check the [Documentation](documents/)
- 💬 Create an [Issue](https://github.com/awong789/dynamics365-knowledge-graph/issues)
- 🐛 Report bugs using the bug report template

**Want to Connect?**
- ⭐ Star this repo to stay updated
- 👀 Watch for releases and updates
- 🔔 Enable notifications for important announcements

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
*Last Updated: October 2024*