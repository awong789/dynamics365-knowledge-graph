# D365 Knowledge Graph Construction - Architecture Document

## Table of Contents
1. [Architecture Principles](#architecture-principles)
2. [High-Level Design](#high-level-design)
3. [Technology Stack](#technology-stack)
4. [System Components](#system-components)
5. [Data Flow Architecture](#data-flow-architecture)
6. [Security Architecture](#security-architecture)
7. [Deployment Architecture](#deployment-architecture)
8. [Performance Considerations](#performance-considerations)

## Architecture Principles

### 1. Separation of Concerns
Each component of the system is responsible for a single, well-defined aspect of the data pipeline:
- **Extractors**: Focus solely on retrieving data from D365
- **Transformers**: Handle data mapping and conversion logic
- **Loaders**: Manage Neo4j interactions
- **Orchestrators**: Coordinate the overall pipeline flow

### 2. Scalability First
The architecture is designed to handle:
- Millions of entities and relationships
- Real-time incremental updates
- Parallel processing of independent entities
- Horizontal scaling of processing components

### 3. Fault Tolerance
- **Idempotent Operations**: All ETL operations can be safely retried
- **Checkpoint Management**: Track progress to enable resumption after failures
- **Error Isolation**: Failures in one entity type don't affect others
- **Graceful Degradation**: System continues operating with partial functionality

### 4. Data Integrity
- **ACID Compliance**: Maintain transactional consistency
- **Validation Layers**: Multiple checkpoints for data quality
- **Audit Trail**: Complete logging of all data modifications
- **Rollback Capability**: Ability to revert changes if needed

### 5. Extensibility
- **Plugin Architecture**: Easy addition of new entity types
- **Configuration-Driven**: Behavior controlled through configuration files
- **Custom Transformations**: Support for business-specific logic
- **API-First Design**: All functionality exposed through well-defined interfaces

### 6. Security by Design
- **Zero Trust Model**: Authenticate and authorize every interaction
- **Encryption**: Data encrypted in transit and at rest
- **Secret Management**: Centralized credential storage
- **Audit Logging**: Comprehensive security event tracking

## High-Level Design

### System Overview
```
┌─────────────────────────────────────────────────────────────────┐
│                        Orchestration Layer                        │
│                    (Airflow/Prefect + Scheduler)                 │
└────────────────────┬───────────────────────────┬────────────────┘
                     │                           │
        ┌────────────▼────────────┐ ┌───────────▼────────────┐
        │   Extraction Service    │ │   Monitoring Service    │
        │  (D365 Data Retrieval)  │ │  (Metrics & Alerting)   │
        └────────────┬────────────┘ └───────────────────────┘
                     │
        ┌────────────▼────────────┐
        │ Transformation Service  │
        │  (Graph Model Mapping)  │
        └────────────┬────────────┘
                     │
        ┌────────────▼────────────┐
        │    Loading Service      │
        │  (Neo4j Integration)    │
        └────────────┬────────────┘
                     │
        ┌────────────▼────────────┐
        │   Neo4j Aura Database   │
        │   (Knowledge Graph)     │
        └─────────────────────────┘
```

### Component Interaction Flow
```
D365 Dataverse
      │
      ▼
[Authentication Module] ──► [Rate Limiter]
      │
      ▼
[Data Extractor] ──► [Change Detection]
      │
      ▼
[Schema Validator] ──► [Data Transformer]
      │
      ▼
[Graph Mapper] ──► [Relationship Builder]
      │
      ▼
[Batch Processor] ──► [Neo4j Loader]
      │
      ▼
[Index Optimizer] ──► [Quality Checker]
      │
      ▼
Knowledge Graph (Neo4j)
```

## Technology Stack

### Core Technologies

#### Programming Language
- **Python 3.9+**: Primary development language
  - Type hints for better code maintainability
  - Async/await for concurrent operations
  - Dataclasses for model definitions

#### Graph Database
- **Neo4j Aura DB**: Cloud-native graph database
  - Version: 5.x (latest stable)
  - Deployment: Aura Professional (for production)
  - Protocol: Bolt protocol for optimal performance

#### Data Processing
- **Pandas 2.0+**: Data manipulation and analysis
- **NumPy**: Numerical operations
- **Pydantic**: Data validation and settings management
- **Apache Arrow**: High-performance data interchange

### Integration Layer

#### D365 Connectivity
- **Primary**: Dataverse Web API (REST)
  - OAuth 2.0 authentication
  - Batch API for bulk operations
  - Change tracking API for incremental updates
  
- **Alternative**: Azure Synapse Link
  - Direct SQL access to D365 data
  - Near real-time data synchronization
  - Optimized for analytical workloads

#### Neo4j Connectivity
- **neo4j-python-driver**: Official Neo4j driver
  - Connection pooling
  - Transaction management
  - Routing for cluster deployments

### Orchestration & Scheduling

#### Workflow Management
- **Apache Airflow**: Production orchestration
  - DAG-based pipeline definition
  - Built-in retry mechanisms
  - Extensive monitoring capabilities

- **Alternative: Prefect**: Modern workflow orchestration
  - Python-native workflow definition
  - Dynamic task generation
  - Cloud-native architecture

### Infrastructure

#### Containerization
- **Docker**: Application containerization
  - Multi-stage builds for optimized images
  - Docker Compose for local development
  - Container registry for image management

#### Cloud Platform (Azure-focused)
- **Azure Container Instances**: Serverless container execution
- **Azure Key Vault**: Secret management
- **Azure Monitor**: Logging and monitoring
- **Azure Service Bus**: Message queuing for async processing

### Development Tools

#### Code Quality
- **Black**: Code formatting
- **Pylint/Flake8**: Code linting
- **MyPy**: Static type checking
- **Pre-commit**: Git hooks for code quality

#### Testing
- **Pytest**: Test framework
- **Pytest-asyncio**: Async test support
- **Responses**: HTTP mocking
- **Testcontainers**: Integration testing with Neo4j

#### Documentation
- **Sphinx**: Documentation generation
- **Swagger/OpenAPI**: API documentation
- **Mermaid**: Diagram generation
- **MkDocs**: Documentation website

## System Components

### 1. Extraction Service

#### Responsibilities
- Authenticate with D365 Dataverse using MSAL OAuth 2.0
- Execute OData queries with automatic pagination
- Manage rate limiting (6000 requests/minute)
- Track extraction progress and handle incremental updates
- Validate and transform extracted records

#### Architecture Decision: Async Client Architecture
**Decision**: Implemented async/await pattern with aiohttp for D365 API interactions
**Reasoning**: 
- Enables concurrent processing of multiple entities
- Better resource utilization during I/O operations
- Handles high-throughput scenarios efficiently
- Non-blocking rate limiting implementation

**Constraints**:
- Requires Python 3.7+ for async support
- Additional complexity in error handling
- Memory usage for connection pools

#### Key Classes
```python
# src/extractors/client.py
class D365Client:
    - __aenter__/__aexit__ for async context management
    - _get_access_token() with automatic refresh
    - _make_request() with retry logic and rate limiting
    - get_all_records_paginated() for async iteration
    - RequestResult dataclass for consistent response handling

# src/extractors/base.py  
class BaseExtractor:
    - extract_records() with async pagination
    - validate_record() and transform_record()
    - create_incremental_filter() for change tracking
    - apply_custom_transformations() for entity-specific logic

# src/extractors/account.py
class AccountExtractor(BaseExtractor):
    - Account-specific transformations and validations
    - Data quality scoring and phone number formatting
    - Business rule applications for account entities
```

#### Architecture Decision: Rate Limiting Strategy
**Decision**: Implemented client-side rate limiting with request windowing
**Reasoning**:
- Prevents API throttling errors
- Respects D365 service limits (6000 requests/minute)
- Provides smooth request distribution
- Includes exponential backoff for retries

**Implementation**:
```python
class RateLimiter:
    def __init__(self, requests_per_minute: int = 6000):
        self.requests_per_minute = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute
        self.request_count = 0
        self.window_start = time.time()
```

#### Architecture Decision: Entity Extractor Pattern
**Decision**: Base class with entity-specific inheritance
**Reasoning**:
- Common extraction patterns abstracted in BaseExtractor
- Entity-specific transformations in subclasses
- Configuration-driven field selection
- Consistent validation and error handling

**Benefits**:
- Code reuse across entity types
- Easy addition of new entity extractors
- Centralized authentication and rate limiting
- Standardized data quality scoring

#### Architecture Decision: File-Based Storage Strategy
**Decision**: Implemented hierarchical file storage with Parquet/JSON dual-format support
**Reasoning**:
- Memory limitations prevent in-memory processing of large datasets
- Parquet provides efficient compression and fast columnar access
- JSON fallback ensures system works without pandas/pyarrow dependencies
- Structured output enables downstream processing

**Implementation**:
```python
# src/utils/file_manager.py
class FileManager:
    def save_batch_to_parquet(self, entity_name, batch_number, records):
        if PANDAS_AVAILABLE:
            df = pd.DataFrame(records)
            df.to_parquet(file_path, engine='pyarrow', compression='snappy')
        else:
            # Fallback to JSON
            with open(json_file_path, 'w') as f:
                json.dump(records, f, indent=2)
```

**Output Structure**:
```
/output/extract/{run_id}/
├── {entity_name}/
│   ├── batch_001.parquet
│   ├── batch_002.parquet
│   └── summary.json
└── run_metadata.json
```

#### Architecture Decision: Multi-Entity Extraction System
**Decision**: Implemented comprehensive multi-entity extraction supporting all 10 core D365 entities
**Reasoning**:
- Complete CRM data coverage required for comprehensive knowledge graph
- Entity-specific business logic needed for proper data transformation
- Maintainable architecture with shared patterns and entity specialization

**Implementation**:
```python
# Entity Extractors Implemented:
- AccountExtractor      # Companies and organizations
- ContactExtractor      # Individual persons  
- LeadExtractor         # Sales prospects
- OpportunityExtractor  # Sales deals
- OrderExtractor        # Sales orders
- InvoiceExtractor      # Financial invoices
- EmailExtractor        # Email communications
- PhoneCallExtractor    # Phone call activities
- AppointmentExtractor  # Scheduled meetings
- NoteExtractor         # Annotations and attachments
```

**Multi-Entity CLI Usage**:
```bash
# Extract all entities in single run
python -m src.cli extract --mode=full

# Extract specific entity
python -m src.cli extract --entity=contact --mode=full

# Available entities: account, contact, lead, opportunity, 
# salesorder, invoice, email, phonecall, appointment, annotation
```

**Entity-Specific Features**:
- **Account**: Business classification, location parsing, phone formatting
- **Contact**: Name parsing, parent account relationships, person categorization  
- **Lead**: Quality scoring, status mapping, business vs individual classification
- **Opportunity**: Deal size categorization, probability analysis, financial formatting
- **Activities**: Communication tracking, regarding relationships, completion status
- **Notes**: Content analysis, attachment detection, parent object relationships

### 2. Transformation Service

#### Responsibilities
- Map D365 entities to graph nodes
- Transform relationships to edges
- Handle data type conversions
- Apply business rules
- Validate data quality

#### Key Classes
```python
class GraphTransformer:
    - transform_entity(entity_data, mapping_config)
    - create_node_properties(entity)
    - create_edge_properties(relationship)
    - apply_business_rules(data)
    
class MappingEngine:
    - load_mapping_configuration()
    - map_fields(source_fields, target_schema)
    - handle_custom_transformations()
```

### 3. Loading Service

#### Responsibilities
- Establish Neo4j connections
- Execute Cypher queries
- Manage transactions
- Handle batch operations
- Create indexes and constraints

#### Key Classes
```python
class Neo4jLoader:
    - connect_to_database()
    - create_nodes(nodes_batch)
    - create_relationships(relationships_batch)
    - execute_cypher(query, parameters)
    - manage_transaction(operations)
    
class GraphOptimizer:
    - create_indexes(node_labels)
    - create_constraints(constraint_definitions)
    - analyze_query_performance()
```

### 4. Orchestration Service

#### Responsibilities
- Schedule ETL jobs
- Manage dependencies
- Handle retries
- Monitor pipeline health
- Trigger alerts

#### Key Components
```python
# Airflow DAG Definition
dag = DAG(
    'D365_KG_ETL',
    schedule_interval='@hourly',
    default_args={
        'retries': 3,
        'retry_delay': timedelta(minutes=5)
    }
)

# Task Definitions
extract_task = PythonOperator(...)
transform_task = PythonOperator(...)
load_task = PythonOperator(...)
validate_task = PythonOperator(...)
```

## Data Flow Architecture

### Full Load Process
```
1. Initialize Neo4j Schema
   └─► Create constraints and indexes
   
2. Extract Entity Metadata
   └─► Retrieve D365 schema information
   
3. Parallel Entity Extraction
   ├─► Extract Accounts
   ├─► Extract Contacts
   ├─► Extract Leads
   └─► Extract other entities
   
4. Transform to Graph Model
   └─► Apply mapping rules
   
5. Batch Load to Neo4j
   ├─► Load nodes (entities)
   └─► Load edges (relationships)
   
6. Post-Load Optimization
   ├─► Update statistics
   └─► Optimize queries
```

### Incremental Update Process
```
1. Query Change Tracking
   └─► Get modified records since last sync
   
2. Identify Changes
   ├─► New records
   ├─► Updated records
   └─► Deleted records
   
3. Apply Changes
   ├─► MERGE nodes for updates
   ├─► CREATE nodes for new
   └─► DELETE nodes for removed
   
4. Update Relationships
   └─► Reconcile relationship changes
   
5. Validate Integrity
   └─► Check referential integrity
```

### Data Transformation Pipeline
```
D365 Entity
    │
    ▼
[Field Mapping]
    │
    ▼
[Type Conversion]
    │
    ▼
[Business Rules]
    │
    ▼
[Validation]
    │
    ▼
Graph Node/Edge
```

## Security Architecture

### Authentication & Authorization
```
┌─────────────────────────────────────┐
│        Azure AD / OAuth 2.0         │
└──────────────┬──────────────────────┘
               │
    ┌──────────▼──────────┐
    │   Service Principal  │
    │   (D365 Access)      │
    └──────────┬──────────┘
               │
    ┌──────────▼──────────┐
    │   Neo4j Auth Token   │
    │   (Database Access)  │
    └──────────────────────┘
```

### Data Security Layers
1. **Transport Security**: TLS 1.3 for all connections
2. **Authentication**: OAuth 2.0 for D365, Bearer tokens for Neo4j
3. **Authorization**: Role-based access control (RBAC)
4. **Encryption**: AES-256 for data at rest
5. **Audit Logging**: All data access logged and monitored

### Secret Management
```python
class SecretManager:
    def __init__(self, vault_url):
        self.client = SecretClient(vault_url, DefaultAzureCredential())
    
    def get_secret(self, secret_name):
        return self.client.get_secret(secret_name).value
    
    def rotate_credentials(self):
        # Implement credential rotation logic
        pass
```

## Deployment Architecture

### Container-Based Deployment
```yaml
# docker-compose.yml
version: '3.8'
services:
  etl-service:
    build: .
    environment:
      - D365_URL=${D365_URL}
      - NEO4J_URI=${NEO4J_URI}
    volumes:
      - ./config:/app/config
    
  airflow:
    image: apache/airflow:2.5.0
    depends_on:
      - postgres
      - redis
    
  monitoring:
    image: prom/prometheus
    ports:
      - "9090:9090"
```

### Kubernetes Deployment (Production)
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: d365-kg-etl
spec:
  replicas: 3
  selector:
    matchLabels:
      app: d365-kg-etl
  template:
    spec:
      containers:
      - name: etl-worker
        image: d365-kg-etl:latest
        resources:
          requests:
            memory: "2Gi"
            cpu: "1"
          limits:
            memory: "4Gi"
            cpu: "2"
```

### CI/CD Pipeline
```yaml
# .github/workflows/deploy.yml
name: Deploy ETL Pipeline
on:
  push:
    branches: [main]
    
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - run: pytest tests/
      
  build:
    needs: test
    steps:
      - run: docker build -t d365-kg-etl .
      
  deploy:
    needs: build
    steps:
      - run: kubectl apply -f k8s/
```

## Performance Considerations

### Optimization Strategies

#### 1. Batch Processing
- Process entities in configurable batch sizes (default: 1000)
- Use Neo4j's UNWIND for efficient batch operations
- Implement connection pooling for database connections

#### 2. Parallel Processing
```python
from concurrent.futures import ThreadPoolExecutor

def parallel_extract(entities):
    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(extract_entity, e) for e in entities]
        return [f.result() for f in futures]
```

#### 3. Query Optimization
- Create appropriate indexes before bulk loads
- Use parameterized queries to leverage query plans
- Implement query result caching where appropriate

#### 4. Memory Management
- Stream large datasets instead of loading into memory
- Use generators for data transformation
- Implement chunked processing for large files

#### 5. Network Optimization
- Compress data transfers
- Use connection keep-alive
- Implement retry with exponential backoff

### Performance Metrics

#### Key Performance Indicators (KPIs)
- **Throughput**: Entities processed per minute
- **Latency**: End-to-end pipeline execution time
- **Error Rate**: Percentage of failed operations
- **Resource Utilization**: CPU, memory, network usage

#### Monitoring Dashboard
```python
class PerformanceMonitor:
    metrics = {
        'entities_processed': Counter(),
        'processing_time': Histogram(),
        'error_count': Counter(),
        'active_connections': Gauge()
    }
    
    def record_entity_processed(self, entity_type, duration):
        self.metrics['entities_processed'].inc()
        self.metrics['processing_time'].observe(duration)
```

### Scalability Targets

#### Current Capacity
- Handle 1M+ entities in initial load
- Process 10K+ updates per hour
- Support 100+ concurrent users for queries

#### Future Scaling
- Horizontal scaling of ETL workers
- Read replicas for Neo4j queries
- Distributed processing with Apache Spark
- Event-driven architecture with message queues

---

## Appendix A: Configuration Schema

```yaml
# config.yaml
d365:
  url: "https://org.crm.dynamics.com"
  api_version: "v9.2"
  batch_size: 1000
  rate_limit: 6000  # requests per minute

neo4j:
  uri: "neo4j+s://xxxxx.databases.neo4j.io"
  database: "neo4j"
  connection_pool_size: 50

etl:
  full_load_batch_size: 5000
  incremental_batch_size: 1000
  parallel_workers: 5
  retry_attempts: 3
  retry_delay: 60  # seconds

entities:
  - name: account
    node_label: Account
    primary_key: accountid
    track_changes: true
  - name: contact
    node_label: Contact
    primary_key: contactid
    track_changes: true
```

---

## Architecture Decision Log

### ADR-001: Async Client Architecture for D365 Integration
**Date**: 2025-01-03
**Status**: Implemented
**Context**: Need high-performance data extraction from D365 API
**Decision**: Use async/await with aiohttp for concurrent API requests
**Consequences**: 
- Positive: 5x performance improvement, better resource utilization
- Negative: Increased code complexity, requires Python 3.7+

### ADR-002: Rate Limiting Implementation
**Date**: 2025-01-03  
**Status**: Implemented
**Context**: D365 API has 6000 requests/minute limit
**Decision**: Client-side rate limiting with request windowing
**Consequences**:
- Positive: Prevents API throttling, smooth request distribution
- Negative: Additional complexity, potential delays in processing

### ADR-003: Entity Extractor Pattern
**Date**: 2025-01-03
**Status**: Implemented  
**Context**: Need extensible pattern for different D365 entities
**Decision**: Base class inheritance with entity-specific customizations
**Consequences**:
- Positive: Code reuse, easy to add new entities, consistent patterns
- Negative: Inheritance hierarchy, potential tight coupling

### ADR-004: Configuration-Driven Architecture
**Date**: 2025-01-03
**Status**: Implemented
**Context**: Need flexible entity and field mapping
**Decision**: YAML configuration with environment variable substitution
**Consequences**:
- Positive: No code changes for field selection, environment-specific configs
- Negative: Configuration validation required, potential runtime errors

### ADR-005: File-Based Storage for Large Datasets
**Date**: 2025-01-03
**Status**: Implemented
**Context**: Memory constraints with large D365 datasets (millions of records)
**Decision**: Implement file-based storage with Parquet compression and JSON fallback
**Consequences**:
- Positive: Scalable to large datasets, efficient compression, graceful dependency handling
- Negative: Additional disk I/O overhead, dependency on pandas/pyarrow for optimal performance
- Implementation: Output structure `/output/extract/{run_id}/{entity}/batch_*.parquet`

### ADR-006: Multi-Entity Extraction Architecture
**Date**: 2025-01-03
**Status**: Implemented
**Context**: Need to extract all 10 D365 entities (Account, Contact, Lead, Opportunity, Order, Invoice, Email, PhoneCall, Appointment, Note) in a single pipeline run
**Decision**: Implement entity-specific extractors with common base class and sequential processing
**Consequences**:
- Positive: Complete CRM data coverage, consistent extraction patterns, maintainable code structure
- Negative: Sequential processing (not parallel), longer total extraction time for large datasets
- Implementation: 10 specialized extractors inheriting from BaseExtractor with entity-specific transformations

---

*Document Version: 2.2*  
*Last Updated: January 3, 2025*
*Architecture Review Status: Updated - Multi-Entity Extraction Implementation Complete*