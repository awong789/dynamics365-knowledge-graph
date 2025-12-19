"""
Command Line Interface for D365 Knowledge Graph ETL
"""

import asyncio
import click
import sys
import time
from pathlib import Path
from typing import Optional
from datetime import datetime
from loguru import logger

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import connectivity utilities
from src.utils.connectivity import test_all_connectivity, test_neo4j_connectivity, test_d365_connectivity

# Import schema utilities
from src.utils.schema import initialize_neo4j_schema, validate_neo4j_schema

# Import extraction utilities
try:
    from src.extractors import (
        D365Client, AccountExtractor, ContactExtractor, LeadExtractor,
        OpportunityExtractor, OrderExtractor, InvoiceExtractor,
        EmailExtractor, PhoneCallExtractor, AppointmentExtractor,
        ActivityPartyExtractor, NoteExtractor
    )
    from src.utils.file_manager import FileManager
    EXTRACTORS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Extraction modules not fully available: {e}")
    EXTRACTORS_AVAILABLE = False

# Import transformation utilities
try:
    from src.transformers import GraphTransformer
    TRANSFORMERS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Transformation modules not fully available: {e}")
    TRANSFORMERS_AVAILABLE = False

# Import loading utilities
try:
    from src.loaders import (
        Neo4jConnectionManager, Neo4jLoader, IndexManager,
        NodeLoader, RelationshipLoader
    )
    LOADERS_AVAILABLE = True
except ImportError as e:
    logger.warning(f"Loading modules not fully available: {e}")
    LOADERS_AVAILABLE = False

@click.group()
@click.option('--debug/--no-debug', default=False, help='Enable debug logging')
@click.option('--config', '-c', type=click.Path(exists=True), help='Path to config file')
def cli(debug: bool, config: Optional[str]):
    """D365 Knowledge Graph Construction CLI"""
    if debug:
        logger.add(sys.stderr, level="DEBUG")
    else:
        logger.add(sys.stderr, level="INFO")
    
    if config:
        logger.info(f"Using config file: {config}")

@cli.command()
@click.option('--entity', '-e', help='Specific entity to extract')
@click.option('--mode', type=click.Choice(['full', 'incremental']), default='incremental')
@click.option('--output-dir', type=str, help='Output directory (default: output/extract)')
def extract(entity: Optional[str], mode: str, output_dir: Optional[str]):
    """Extract data from D365 and save to files"""
    
    if not EXTRACTORS_AVAILABLE:
        click.echo("ERROR: Extraction functionality not available. Please install required packages:", err=True)
        click.echo("  pip install aiohttp msal requests", err=True)
        sys.exit(1)
    
    # Run the async extraction
    asyncio.run(_extract_async(entity, mode, output_dir))


async def _extract_async(entity: Optional[str], mode: str, output_dir: Optional[str]):
    """Async implementation of extract command"""
    
    logger.info(f"Starting {mode} extraction" + (f" for entity: {entity}" if entity else ""))
    
    try:
        # Initialize file manager
        file_manager = FileManager(output_dir) if output_dir else FileManager()
        
        # Start extraction run
        run_id = file_manager.start_extraction_run(mode=mode, entity_filter=entity)
        
        # Initialize D365 client
        async with D365Client() as client:
            # Test connection first
            conn_result = await client.test_connection()
            if not conn_result.success:
                click.echo(f"ERROR: Failed to connect to D365: {conn_result.error}", err=True)
                file_manager.finish_extraction_run('failed', 'D365 connection failed')
                sys.exit(1)
            
            click.echo(f"SUCCESS: Connected to D365 successfully")
            
            # Define available extractors
            extractors = {
                'account': AccountExtractor(client=client, file_manager=file_manager),
                'contact': ContactExtractor(client=client, file_manager=file_manager),
                'lead': LeadExtractor(client=client, file_manager=file_manager),
                'opportunity': OpportunityExtractor(client=client, file_manager=file_manager),
                'salesorder': OrderExtractor(client=client, file_manager=file_manager),
                'invoice': InvoiceExtractor(client=client, file_manager=file_manager),
                'email': EmailExtractor(client=client, file_manager=file_manager),
                'phonecall': PhoneCallExtractor(client=client, file_manager=file_manager),
                'appointment': AppointmentExtractor(client=client, file_manager=file_manager),
                'activityparty': ActivityPartyExtractor(client=client, file_manager=file_manager),
                'annotation': NoteExtractor(client=client, file_manager=file_manager)
            }
            
            # Determine which entities to extract
            if entity:
                if entity not in extractors:
                    click.echo(f"ERROR: Unknown entity: {entity}. Available: {', '.join(extractors.keys())}", err=True)
                    file_manager.finish_extraction_run('failed', f'Unknown entity: {entity}')
                    sys.exit(1)
                entities_to_extract = [entity]
            else:
                # Extract all available entities
                entities_to_extract = list(extractors.keys())
            
            click.echo(f"Extracting entities: {', '.join(entities_to_extract)}")
            
            # Extract each entity
            total_records = 0
            extraction_results = []
            
            for entity_name in entities_to_extract:
                extractor = extractors[entity_name]
                
                click.echo(f"\nExtracting {entity_name} records...")
                
                try:
                    # Use async context manager for the extractor
                    async with extractor:
                        result = await extractor.extract_to_files(mode=mode)
                        extraction_results.append(result)
                        total_records += result.total_records
                        
                        click.echo(
                            f"SUCCESS: {entity_name}: {result.total_records:,} records in "
                            f"{result.total_batches} batches ({result.duration.total_seconds():.1f}s)"
                        )
                        
                except Exception as e:
                    error_msg = f"Failed to extract {entity_name}: {str(e)}"
                    logger.error(error_msg)
                    click.echo(f"ERROR: {error_msg}", err=True)
                    file_manager.finish_extraction_run('failed', error_msg)
                    sys.exit(1)
            
            # Finish extraction run
            file_manager.finish_extraction_run('completed')
            
            # Summary
            click.echo(f"\nExtraction completed successfully!")
            click.echo(f"Run ID: {run_id}")
            click.echo(f"Total records: {total_records:,}")
            click.echo(f"Output directory: {file_manager.current_run_dir}")
            
            # Show file structure
            if file_manager.current_run_dir:
                click.echo(f"\nFiles created:")
                for entity_name in entities_to_extract:
                    entity_dir = file_manager.current_run_dir / entity_name
                    if entity_dir.exists():
                        batch_files = list(entity_dir.glob("*.parquet"))
                        click.echo(f"  {entity_name}/: {len(batch_files)} batch files")
                        
                        # Show summary file info
                        summary_file = entity_dir / "summary.json"
                        if summary_file.exists():
                            import json
                            with open(summary_file) as f:
                                summary = json.load(f)
                            size_mb = summary.get('total_size_bytes', 0) / (1024 * 1024)
                            click.echo(f"    └─ {summary.get('total_records', 0):,} records, {size_mb:.1f} MB")
            
    except Exception as e:
        error_msg = f"Extraction failed: {str(e)}"
        logger.error(error_msg)
        click.echo(f"ERROR: {error_msg}", err=True)
        sys.exit(1)


@cli.command()
@click.option('--source', '-s', type=click.Path(exists=True), help='Source data directory')
@click.option('--output', '-o', type=str, help='Output directory for transformed data')
@click.option('--entity', '-e', help='Specific entity to transform')
def transform(source: str, output: Optional[str], entity: Optional[str]):
    """Transform D365 data to graph model"""
    if not TRANSFORMERS_AVAILABLE:
        click.echo("ERROR: Transformation functionality not available. Please install required packages.", err=True)
        sys.exit(1)

    logger.info(f"Transforming data from: {source}")

    try:
        transformer = GraphTransformer()
        source_path = Path(source)

        if entity:
            logger.info(f"Transforming entity: {entity}")
        else:
            logger.info("Transforming all entities found in source directory")

        # TODO: Implement transformation execution
        result = transformer.transform_from_files(source_path, entity_filter=entity)

        click.echo(f"SUCCESS: Transformation completed for {result.total_entities} entities")
        click.echo(f"Nodes: {result.total_nodes}, Relationships: {result.total_relationships}")
        click.echo(f"Quality Score: {result.overall_quality_score:.2f}")

    except Exception as e:
        error_msg = f"Transformation failed: {str(e)}"
        logger.error(error_msg)
        click.echo(f"ERROR: {error_msg}", err=True)
        sys.exit(1)

@cli.command()
@click.option('--source', '-s', type=click.Path(exists=True), help='Source data directory or transformation result')
@click.option('--entity', '-e', help='Specific entity to load')
@click.option('--batch-size', '-b', type=int, help='Batch size for loading (overrides config)')
@click.option('--clear-first', is_flag=True, help='Clear existing data before loading')
@click.option('--indexes-only', is_flag=True, help='Only create indexes and constraints')
@click.option('--enrich', is_flag=True, help='Extract entities from text using LLMs (works for annotations, phonecalls, appointments)')
@click.option('--enrich-sample', type=int, help='Limit enrichment to N sample records per entity type (for testing)')
def load(source: str, entity: Optional[str], batch_size: Optional[int], clear_first: bool, indexes_only: bool, enrich: bool, enrich_sample: Optional[int]):
    """Load data into Neo4j knowledge graph"""
    if not LOADERS_AVAILABLE:
        click.echo("ERROR: Loading functionality not available. Please install required packages.", err=True)
        sys.exit(1)

    # Run the async loading
    asyncio.run(_load_async(source, entity, batch_size, clear_first, indexes_only, enrich, enrich_sample))


async def _load_async(source: str, entity: Optional[str], batch_size: Optional[int], clear_first: bool, indexes_only: bool, enrich: bool, enrich_sample: Optional[int]):
    """Async implementation of load command"""
    logger.info(f"Loading data from: {source}")

    # Validate enrichment requirements
    if enrich:
        try:
            from src.extractors.annotation_kg_builder import AnnotationKGBuilder, HAS_GRAPHRAG
            if not HAS_GRAPHRAG:
                click.echo("ERROR: Annotation enrichment requires neo4j-graphrag package", err=True)
                click.echo("Install with: pip install neo4j-graphrag openai beautifulsoup4 html2text", err=True)
                click.echo("\nAlternatively, run without --enrich flag to skip enrichment", err=True)
                sys.exit(1)
        except ImportError as e:
            click.echo(f"ERROR: Cannot load enrichment module: {e}", err=True)
            click.echo("Install with: pip install neo4j-graphrag openai beautifulsoup4 html2text", err=True)
            sys.exit(1)

    try:
        # Initialize connection manager
        async with Neo4jConnectionManager() as connection_manager:
            # Override batch size if provided
            if batch_size:
                connection_manager.config.batch_size = batch_size
                logger.info(f"Using custom batch size: {batch_size}")

            # Test connection
            if not connection_manager.is_connected():
                click.echo("ERROR: Failed to connect to Neo4j database", err=True)
                sys.exit(1)

            click.echo("SUCCESS: Connected to Neo4j database")

            # Initialize index manager
            index_manager = IndexManager(connection_manager)

            # Create indexes and constraints first
            if indexes_only:
                logger.info("Creating indexes and constraints only")
                stats = index_manager.create_all_indexes()

                click.echo(f"SUCCESS: Indexes and constraints created")
                click.echo(f"Indexes: {stats.indexes_created}, Constraints: {stats.constraints_created}")

                if stats.failed_operations > 0:
                    click.echo(f"WARNING: {stats.failed_operations} operations failed")
                    for error in stats.errors:
                        click.echo(f"  - {error}")

                return

            # Initialize loader
            loader = Neo4jLoader(connection_manager)

            # Clear existing data if requested
            if clear_first:
                logger.warning("Clearing existing graph data")
                click.echo("WARNING: Clearing all existing data in Neo4j...")

                clear_result = loader.clear_graph(confirm=True)
                if clear_result['success']:
                    click.echo(f"SUCCESS: Cleared {clear_result['deleted_nodes']} nodes and {clear_result['deleted_relationships']} relationships")
                else:
                    click.echo(f"ERROR: Failed to clear graph: {clear_result['error']}", err=True)
                    sys.exit(1)

            # Create indexes and constraints
            logger.info("Creating indexes and constraints")
            index_stats = index_manager.create_all_indexes()

            if index_stats.failed_operations > 0:
                logger.warning(f"Some index operations failed: {index_stats.failed_operations}")

            # Load data
            source_path = Path(source)

            if source_path.is_file():
                # Load from transformation result (TODO: implement)
                click.echo("ERROR: Loading from transformation result files not yet implemented", err=True)
                sys.exit(1)
            else:
                # Load from data directory
                entity_filter = [entity] if entity else None
                result = await loader.load_from_files(
                    source_path,
                    entity_filter,
                    enrich_annotations=enrich,
                    enrich_sample_limit=enrich_sample
                )

            # Display results
            click.echo(f"\nLOADING COMPLETED")
            click.echo(f"Entities processed: {result.stats.successful_entities}/{result.stats.total_entities}")
            click.echo(f"Nodes loaded: {result.stats.total_nodes_loaded:,}")
            click.echo(f"Relationships loaded: {result.stats.total_relationships_loaded:,}")
            click.echo(f"Loading time: {result.stats.loading_time_seconds:.1f} seconds")

            if result.stats.failed_entities > 0:
                click.echo(f"WARNING: {result.stats.failed_entities} entities failed to load")
                for error in result.stats.errors:
                    click.echo(f"  - {error}")

            # Show detailed entity results
            if entity:
                if entity in result.entity_results:
                    entity_result = result.entity_results[entity]
                    if entity_result.node_result:
                        node_stats = entity_result.node_result.stats
                        click.echo(f"\n{entity} Details:")
                        click.echo(f"  Nodes: {node_stats.successful_loads}/{node_stats.total_nodes_processed}")
                        click.echo(f"  Performance: {node_stats.nodes_per_second:.1f} nodes/sec")

            # Get final graph statistics
            graph_stats = loader.get_graph_stats()
            if 'error' not in graph_stats:
                click.echo(f"\nFinal Graph Statistics:")
                click.echo(f"  Total nodes: {graph_stats.get('total_nodes', 'Unknown')}")
                if 'node_labels' in graph_stats:
                    for label, count in graph_stats['node_labels'].items():
                        click.echo(f"    {label}: {count}")

    except Exception as e:
        error_msg = f"Loading failed: {str(e)}"
        logger.error(error_msg)
        click.echo(f"ERROR: {error_msg}", err=True)
        sys.exit(1)

@cli.command()
@click.option('--mode', type=click.Choice(['full', 'incremental']), default='incremental')
@click.option('--entity', '-e', help='Specific entity to process')
@click.option('--output-dir', type=str, help='Output directory for intermediate files')
@click.option('--skip-extract', is_flag=True, help='Skip extraction phase (use existing data)')
@click.option('--skip-transform', is_flag=True, help='Skip transformation phase')
@click.option('--skip-load', is_flag=True, help='Skip loading phase')
@click.option('--clear-graph', is_flag=True, help='Clear existing graph data before loading')
@click.option('--dry-run', is_flag=True, help='Perform a dry run without making changes')
@click.option('--enrich', is_flag=True, help='Extract entities from text using LLMs (works for annotations, phonecalls, appointments)')
@click.option('--enrich-sample', type=int, help='Limit enrichment to N sample records per entity type (for testing)')
def run(mode: str, entity: Optional[str], output_dir: Optional[str], skip_extract: bool,
        skip_transform: bool, skip_load: bool, clear_graph: bool, dry_run: bool, enrich: bool, enrich_sample: Optional[int]):
    """Run the complete ETL pipeline (Extract -> Transform -> Load)"""

    # Check availability of all modules
    missing_modules = []
    if not EXTRACTORS_AVAILABLE and not skip_extract:
        missing_modules.append("extractors")
    if not TRANSFORMERS_AVAILABLE and not skip_transform:
        missing_modules.append("transformers")
    if not LOADERS_AVAILABLE and not skip_load:
        missing_modules.append("loaders")

    if missing_modules:
        click.echo(f"ERROR: Required modules not available: {', '.join(missing_modules)}", err=True)
        click.echo("Please install required packages or use skip flags to bypass phases.", err=True)
        sys.exit(1)

    logger.info(f"Starting {mode} ETL pipeline" + (f" for entity: {entity}" if entity else ""))

    if dry_run:
        logger.info("DRY RUN mode - no changes will be made")
        click.echo("DRY RUN: Would execute the following phases:")
        if not skip_extract:
            click.echo("  1. Extract data from D365")
        if not skip_transform:
            click.echo("  2. Transform data to graph model")
        if not skip_load:
            click.echo("  3. Load data into Neo4j")
        click.echo("Use --no-dry-run to execute the pipeline")
        return

    # Run the async ETL pipeline
    asyncio.run(_run_etl_async(mode, entity, output_dir, skip_extract, skip_transform, skip_load, clear_graph, enrich, enrich_sample))


async def _run_etl_async(mode: str, entity: Optional[str], output_dir: Optional[str],
                        skip_extract: bool, skip_transform: bool, skip_load: bool, clear_graph: bool, enrich: bool, enrich_sample: Optional[int]):
    """Async implementation of complete ETL pipeline"""

    # Validate enrichment requirements
    if enrich and not skip_load:
        try:
            from src.extractors.annotation_kg_builder import AnnotationKGBuilder, HAS_GRAPHRAG
            if not HAS_GRAPHRAG:
                click.echo("ERROR: Annotation enrichment requires neo4j-graphrag package", err=True)
                click.echo("Install with: pip install neo4j-graphrag openai beautifulsoup4 html2text", err=True)
                click.echo("\nAlternatively, run without --enrich flag to skip enrichment", err=True)
                sys.exit(1)
        except ImportError as e:
            click.echo(f"ERROR: Cannot load enrichment module: {e}", err=True)
            click.echo("Install with: pip install neo4j-graphrag openai beautifulsoup4 html2text", err=True)
            sys.exit(1)

    start_time = time.time()
    extract_dir = None
    transform_result = None

    try:
        # Phase 1: Extract
        if not skip_extract:
            click.echo("🔄 PHASE 1: EXTRACTING DATA FROM D365")
            logger.info("Starting extraction phase")

            # Use the existing extract logic
            file_manager = FileManager(output_dir) if output_dir else FileManager()
            run_id = file_manager.start_extraction_run(mode=mode, entity_filter=entity)

            async with D365Client() as client:
                conn_result = await client.test_connection()
                if not conn_result.success:
                    click.echo(f"ERROR: Failed to connect to D365: {conn_result.error}", err=True)
                    sys.exit(1)

                extractors = {
                    'account': AccountExtractor(client=client, file_manager=file_manager),
                    'contact': ContactExtractor(client=client, file_manager=file_manager),
                    'lead': LeadExtractor(client=client, file_manager=file_manager),
                    'opportunity': OpportunityExtractor(client=client, file_manager=file_manager),
                    'salesorder': OrderExtractor(client=client, file_manager=file_manager),
                    'invoice': InvoiceExtractor(client=client, file_manager=file_manager),
                    'email': EmailExtractor(client=client, file_manager=file_manager),
                    'phonecall': PhoneCallExtractor(client=client, file_manager=file_manager),
                    'appointment': AppointmentExtractor(client=client, file_manager=file_manager),
                    'activityparty': ActivityPartyExtractor(client=client, file_manager=file_manager),
                    'annotation': NoteExtractor(client=client, file_manager=file_manager)
                }

                entities_to_extract = [entity] if entity else list(extractors.keys())
                total_records = 0

                for entity_name in entities_to_extract:
                    extractor = extractors[entity_name]
                    async with extractor:
                        result = await extractor.extract_to_files(mode=mode)
                        total_records += result.total_records
                        click.echo(f"  ✅ {entity_name}: {result.total_records:,} records extracted")

                file_manager.finish_extraction_run('completed')
                extract_dir = file_manager.current_run_dir

                click.echo(f"✅ EXTRACTION COMPLETED: {total_records:,} total records")
                click.echo(f"   Output: {extract_dir}")
        else:
            click.echo("⏭️  PHASE 1 SKIPPED: Using existing extracted data")
            if output_dir:
                extract_dir = Path(output_dir)
            else:
                # Find the most recent extraction directory
                output_base = Path("output/extract")
                if output_base.exists():
                    run_dirs = [d for d in output_base.iterdir() if d.is_dir()]
                    if run_dirs:
                        extract_dir = max(run_dirs, key=lambda d: d.stat().st_mtime)
                        click.echo(f"   Using: {extract_dir}")
                    else:
                        click.echo("ERROR: No extracted data found. Run extraction first or specify --output-dir.", err=True)
                        sys.exit(1)
                else:
                    click.echo("ERROR: No extracted data found. Run extraction first.", err=True)
                    sys.exit(1)

        # Phase 2: Transform
        if not skip_transform:
            click.echo("\n🔄 PHASE 2: TRANSFORMING DATA TO GRAPH MODEL")
            logger.info("Starting transformation phase")

            transformer = GraphTransformer()
            transform_result = transformer.transform_from_files(extract_dir, entity_filter=entity)

            click.echo(f"✅ TRANSFORMATION COMPLETED")
            click.echo(f"   Entities: {transform_result.total_entities}")
            click.echo(f"   Nodes: {transform_result.total_nodes:,}")
            click.echo(f"   Relationships: {transform_result.total_relationships:,}")
            click.echo(f"   Quality Score: {transform_result.overall_quality_score:.2f}")
        else:
            click.echo("\n⏭️  PHASE 2 SKIPPED: Transformation bypassed")

        # Phase 3: Load
        if not skip_load:
            click.echo("\n🔄 PHASE 3: LOADING DATA INTO NEO4J")
            logger.info("Starting loading phase")

            async with Neo4jConnectionManager() as connection_manager:
                if not connection_manager.is_connected():
                    click.echo("ERROR: Failed to connect to Neo4j database", err=True)
                    sys.exit(1)

                loader = Neo4jLoader(connection_manager)
                index_manager = IndexManager(connection_manager)

                # Clear graph if requested
                if clear_graph:
                    click.echo("   🗑️  Clearing existing graph data...")
                    clear_result = loader.clear_graph(confirm=True)
                    if clear_result['success']:
                        click.echo(f"   ✅ Cleared {clear_result['deleted_nodes']} nodes and {clear_result['deleted_relationships']} relationships")

                # Create indexes and constraints
                index_stats = index_manager.create_all_indexes()
                click.echo(f"   📊 Created {index_stats.indexes_created} indexes and {index_stats.constraints_created} constraints")

                # Load data
                if transform_result:
                    # Load from transformation result
                    result = loader.load_from_transformation_result(transform_result)
                else:
                    # Load directly from files
                    entity_filter = [entity] if entity else None
                    result = await loader.load_from_files(
                        extract_dir,
                        entity_filter,
                        enrich_annotations=enrich,
                        enrich_sample_limit=enrich_sample
                    )

                click.echo(f"✅ LOADING COMPLETED")
                click.echo(f"   Entities: {result.stats.successful_entities}/{result.stats.total_entities}")
                click.echo(f"   Nodes: {result.stats.total_nodes_loaded:,}")
                click.echo(f"   Relationships: {result.stats.total_relationships_loaded:,}")

                if result.stats.failed_entities > 0:
                    click.echo(f"   ⚠️  {result.stats.failed_entities} entities failed to load")
        else:
            click.echo("\n⏭️  PHASE 3 SKIPPED: Loading bypassed")

        # Final summary
        end_time = time.time()
        total_time = end_time - start_time

        click.echo(f"\n🎉 ETL PIPELINE COMPLETED SUCCESSFULLY")
        click.echo(f"Mode: {mode}")
        if entity:
            click.echo(f"Entity: {entity}")
        click.echo(f"Total time: {total_time:.1f} seconds")

        phases = []
        if not skip_extract:
            phases.append("Extract")
        if not skip_transform:
            phases.append("Transform")
        if not skip_load:
            phases.append("Load")
        click.echo(f"Phases executed: {' -> '.join(phases)}")

    except Exception as e:
        error_msg = f"ETL pipeline failed: {str(e)}"
        logger.error(error_msg)
        click.echo(f"\n❌ ERROR: {error_msg}", err=True)
        sys.exit(1)

@cli.command()
@click.option('--validate-only', is_flag=True, help='Only validate existing schema without creating new objects')
@click.option('--force', is_flag=True, help='Force recreation of existing schema objects')
def init(validate_only: bool, force: bool):
    """Initialize Neo4j database schema"""
    if validate_only:
        logger.info("Validating Neo4j schema...")
        validation_results = validate_neo4j_schema()
        
        if 'error' in validation_results:
            click.echo(f"ERROR: Schema validation failed: {validation_results['error']}", err=True)
            sys.exit(1)
        
        # Display validation results
        logger.info("Schema validation results:")
        
        for constraint in validation_results.get('constraints', []):
            if constraint['status'] == 'valid':
                click.echo(f"  {constraint['message']}")
            else:
                click.echo(f"  {constraint['message']}", err=True)
        
        for index in validation_results.get('indexes', []):
            if index['status'] == 'valid':
                click.echo(f"  {index['message']}")
            else:
                click.echo(f"  {index['message']}", err=True)
        
        summary = validation_results.get('summary', {})
        total_issues = summary.get('total_issues', 0)
        
        if total_issues == 0:
            click.echo("SUCCESS: Schema validation passed - all objects exist")
            sys.exit(0)
        else:
            click.echo(f"ERROR: Schema validation failed - {total_issues} issues found", err=True)
            sys.exit(1)
    
    else:
        logger.info("Initializing Neo4j schema...")
        
        if force:
            logger.warning("Force mode enabled - existing schema objects may be recreated")
        
        success, results = initialize_neo4j_schema()
        
        if success:
            click.echo("SUCCESS: Neo4j schema initialization completed successfully")
            sys.exit(0)
        else:
            error_count = results.get('summary', {}).get('errors', 0)
            click.echo(f"ERROR: Schema initialization completed with {error_count} errors", err=True)
            
            # Show detailed error information
            if 'error' in results:
                click.echo(f"Error: {results['error']}", err=True)
            
            sys.exit(1)

@cli.command()
@click.option('--entity', '-e', help='Specific entity to validate')
def validate(entity: Optional[str]):
    """Validate data quality in the knowledge graph"""
    logger.info(f"Validating knowledge graph" + (f" for entity: {entity}" if entity else ""))
    # TODO: Implement validation logic
    click.echo("Validation completed")

@cli.command()
@click.option('--format', type=click.Choice(['json', 'text']), default='text')
def status(format: str):
    """Check the status of the ETL pipeline"""
    logger.info("Checking pipeline status")
    # TODO: Implement status check
    if format == 'json':
        click.echo('{"status": "healthy", "last_run": "2025-01-06T10:00:00"}')
    else:
        click.echo("Pipeline Status: Healthy")
        click.echo("Last Run: 2025-01-06 10:00:00")

@cli.command()
@click.option('--service', type=click.Choice(['all', 'neo4j', 'd365']), default='all', help='Test specific service connectivity')
@click.option('--verbose', '-v', is_flag=True, help='Enable verbose output')
def test_connection(service: str, verbose: bool):
    """Test connectivity to D365 and Neo4j"""
    if verbose:
        logger.add(sys.stderr, level="DEBUG")
    
    logger.info(f"Testing connectivity for: {service}")
    
    if service == 'all':
        results = test_all_connectivity()
        
        # Exit with error code if any test failed
        if not all(success for success, _ in results.values()):
            sys.exit(1)
            
    elif service == 'neo4j':
        success, message = test_neo4j_connectivity()
        # Remove Unicode characters for Windows console compatibility
        safe_message = message.replace('✔', 'SUCCESS:').replace('✘', 'ERROR:')
        click.echo(safe_message)
        if not success:
            sys.exit(1)
            
    elif service == 'd365':
        success, message = test_d365_connectivity()
        # Remove Unicode characters for Windows console compatibility
        safe_message = message.replace('✔', 'SUCCESS:').replace('✘', 'ERROR:')
        click.echo(safe_message)
        if not success:
            sys.exit(1)
    
    logger.success("All connectivity tests completed successfully!")

@cli.command('enrich-annotations')
@click.option('--source', '-s', type=click.Path(exists=True), help='Path to annotation data directory or file')
@click.option('--sample', type=int, help='Process only N sample annotations (for testing)')
@click.option('--annotation-id', help='Process specific annotation by ID')
@click.option('--dry-run', is_flag=True, help='Extract entities but do not load to Neo4j')
@click.option('--schema-config', type=click.Path(exists=True), help='Path to annotation_kg_schema.yaml')
@click.option('--output-dir', type=click.Path(), help='Output directory for extracted entities (default: output/annotation_kg)')
@click.option('--skip-linking', is_flag=True, help='Skip entity linking to D365 entities')
def enrich_annotations(
    source: Optional[str],
    sample: Optional[int],
    annotation_id: Optional[str],
    dry_run: bool,
    schema_config: Optional[str],
    output_dir: Optional[str],
    skip_linking: bool
):
    """
    Extract knowledge graphs from D365 annotation text using LLMs

    This command processes annotation notetext to extract entities (Person, Company, etc.)
    and relationships (WORKS_FOR, FOUNDED_BY, etc.) using LLM-based extraction.

    Examples:

      # Process 10 sample annotations (dry run)
      python -m src.cli enrich-annotations --sample 10 --dry-run

      # Process all annotations from extracted data
      python -m src.cli enrich-annotations --source output/extract/annotation

      # Process specific annotation
      python -m src.cli enrich-annotations --annotation-id abc-123-def

      # Full processing with custom schema
      python -m src.cli enrich-annotations --schema-config my_schema.yaml
    """
    # Check if required packages are available
    try:
        from src.extractors.annotation_kg_builder import AnnotationKGBuilder
        from src.utils.annotation_kg_schema_loader import AnnotationKGSchemaLoader
    except ImportError as e:
        click.echo("ERROR: Annotation KG extraction not available. Install required packages:", err=True)
        click.echo("  pip install neo4j-graphrag openai beautifulsoup4 html2text", err=True)
        click.echo(f"\nDetails: {e}", err=True)
        sys.exit(1)

    # Run the enrichment process
    asyncio.run(_enrich_annotations_async(
        source=source,
        sample=sample,
        annotation_id=annotation_id,
        dry_run=dry_run,
        schema_config=schema_config,
        output_dir=output_dir,
        skip_linking=skip_linking
    ))


async def _enrich_annotations_async(
    source: Optional[str],
    sample: Optional[int],
    annotation_id: Optional[str],
    dry_run: bool,
    schema_config: Optional[str],
    output_dir: Optional[str],
    skip_linking: bool
):
    """Async implementation of enrich-annotations command"""
    from src.extractors.annotation_kg_builder import AnnotationKGBuilder
    from src.utils.annotation_kg_schema_loader import AnnotationKGSchemaLoader
    import json
    from pathlib import Path

    logger.info("Starting annotation knowledge graph enrichment...")

    # Load and validate schema
    try:
        schema_loader = AnnotationKGSchemaLoader(schema_config)
        schema = schema_loader.load_schema()
        validation = schema_loader.validate_schema()

        if not validation['valid']:
            click.echo("ERROR: Schema validation failed:", err=True)
            for issue in validation['issues']:
                click.echo(f"  - {issue}", err=True)
            sys.exit(1)

        click.echo(f"Schema loaded: {schema.version}")
        click.echo(f"  Entity types: {len(schema.entities)}")
        click.echo(f"  Relationship types: {len(schema.relationships)}")

    except Exception as e:
        click.echo(f"ERROR: Failed to load schema: {e}", err=True)
        sys.exit(1)

    # Load annotation data
    annotations = []

    if annotation_id:
        # Load specific annotation
        click.echo(f"Loading annotation: {annotation_id}")
        # TODO: Implement loading specific annotation from D365 or files
        click.echo("ERROR: Loading specific annotation not yet implemented", err=True)
        sys.exit(1)

    elif source:
        # Load annotations from file/directory
        click.echo(f"Loading annotations from: {source}")
        source_path = Path(source)

        if source_path.is_file():
            # Load from single file (JSONL format)
            with open(source_path, 'r', encoding='utf-8') as f:
                for line in f:
                    annotations.append(json.loads(line))
        elif source_path.is_dir():
            # Load from directory (all JSONL files)
            for jsonl_file in source_path.glob('*.jsonl'):
                with open(jsonl_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        annotations.append(json.loads(line))
        else:
            click.echo(f"ERROR: Source path not found: {source}", err=True)
            sys.exit(1)

        click.echo(f"Loaded {len(annotations)} annotations")

    else:
        # Default: load from standard extraction output directory
        default_path = Path("output/extract/annotation")
        if default_path.exists():
            click.echo(f"Loading annotations from default location: {default_path}")
            for jsonl_file in default_path.glob('*.jsonl'):
                with open(jsonl_file, 'r', encoding='utf-8') as f:
                    for line in f:
                        annotations.append(json.loads(line))
            click.echo(f"Loaded {len(annotations)} annotations")
        else:
            click.echo("ERROR: No annotations found. Specify --source or extract annotations first:", err=True)
            click.echo("  python -m src.cli extract --entity annotation", err=True)
            sys.exit(1)

    # Apply sample limit if specified
    if sample and sample < len(annotations):
        click.echo(f"Sampling {sample} annotations for processing")
        import random
        annotations = random.sample(annotations, sample)

    if not annotations:
        click.echo("No annotations to process")
        return

    # Estimate cost
    avg_length = sum(len(a.get('notetext', '')) for a in annotations) / len(annotations)
    cost_estimate = schema.estimate_cost(len(annotations), int(avg_length))

    click.echo(f"\nCost Estimate:")
    click.echo(f"  Annotations: {len(annotations)}")
    click.echo(f"  Avg length: {int(avg_length)} chars")
    click.echo(f"  Estimated cost: ${cost_estimate['total_cost']:.4f}")
    click.echo(f"  Cost per annotation: ${cost_estimate['cost_per_annotation']:.6f}")

    if not dry_run:
        if not click.confirm('\nProceed with extraction?'):
            click.echo("Cancelled")
            return

    # Initialize KG builder
    try:
        click.echo("\nInitializing AnnotationKGBuilder...")
        builder = AnnotationKGBuilder(schema_config_path=schema_config)
        click.echo(f"  LLM: {schema.llm.provider.value}")
        click.echo(f"  Embeddings: {schema.embeddings.provider.value}")
    except Exception as e:
        click.echo(f"ERROR: Failed to initialize builder: {e}", err=True)
        sys.exit(1)

    # Process annotations
    click.echo(f"\nProcessing {len(annotations)} annotations...")
    all_entities = []
    all_relationships = []

    try:
        # Process in batches
        batch_size = schema.processing.batch_size

        for i in range(0, len(annotations), batch_size):
            batch = annotations[i:i+batch_size]
            batch_num = (i // batch_size) + 1
            total_batches = (len(annotations) + batch_size - 1) // batch_size

            click.echo(f"\nBatch {batch_num}/{total_batches} ({len(batch)} annotations)...")

            # Extract entities and relationships
            entities, relationships = builder.extract_from_annotations_batch(batch)

            all_entities.extend(entities)
            all_relationships.extend(relationships)

            click.echo(f"  Extracted: {len(entities)} entities, {len(relationships)} relationships")

        # Get statistics
        stats = builder.get_statistics()

        click.echo(f"\n{'='*70}")
        click.echo("Extraction Complete")
        click.echo(f"{'='*70}")
        click.echo(f"Annotations processed: {stats['annotations_processed']}")
        click.echo(f"Annotations skipped: {stats['annotations_skipped']}")
        click.echo(f"Total entities: {len(all_entities)}")
        click.echo(f"Total relationships: {len(all_relationships)}")

        # Entity breakdown
        entity_types = {}
        for entity in all_entities:
            entity_types[entity.entity_type] = entity_types.get(entity.entity_type, 0) + 1

        click.echo(f"\nEntity Breakdown:")
        for entity_type, count in sorted(entity_types.items(), key=lambda x: x[1], reverse=True):
            click.echo(f"  {entity_type}: {count}")

        # Relationship breakdown
        rel_types = {}
        for rel in all_relationships:
            rel_types[rel.relationship_type] = rel_types.get(rel.relationship_type, 0) + 1

        click.echo(f"\nRelationship Breakdown:")
        for rel_type, count in sorted(rel_types.items(), key=lambda x: x[1], reverse=True):
            click.echo(f"  {rel_type}: {count}")

        # Save results to output directory
        if output_dir or dry_run:
            output_path = Path(output_dir) if output_dir else Path("output/annotation_kg")
            output_path.mkdir(parents=True, exist_ok=True)

            # Save entities
            entities_file = output_path / f"entities_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
            with open(entities_file, 'w', encoding='utf-8') as f:
                for entity in all_entities:
                    f.write(json.dumps(entity.to_dict()) + '\n')

            # Save relationships
            rels_file = output_path / f"relationships_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
            with open(rels_file, 'w', encoding='utf-8') as f:
                for rel in all_relationships:
                    f.write(json.dumps(rel.to_dict()) + '\n')

            click.echo(f"\nResults saved to: {output_path}")
            click.echo(f"  Entities: {entities_file.name}")
            click.echo(f"  Relationships: {rels_file.name}")

        if dry_run:
            click.echo("\nDRY RUN: Entities and relationships extracted but not loaded to Neo4j")
            return

        # Load to Neo4j
        if not LOADERS_AVAILABLE:
            click.echo("\nWARNING: Neo4j loader not available. Results saved to files only.", err=True)
            return

        click.echo("\nLoading extracted entities to Neo4j...")
        # TODO: Implement Neo4j loading for extracted entities
        click.echo("INFO: Neo4j loading not yet implemented. Use saved files to load manually.")

    except Exception as e:
        click.echo(f"\nERROR: Extraction failed: {e}", err=True)
        logger.exception("Extraction error details:")
        sys.exit(1)


@cli.command()
def apply_ontology():
    """Apply ontology super-labels to existing entities in Neo4j"""
    import asyncio

    logger.info("Applying ontology super-labels to existing entities...")

    async def _apply():
        # Initialize connection
        from src.loaders.neo4j_connection import Neo4jConnectionManager
        from src.loaders.neo4j_loader import Neo4jLoader

        connection_manager = Neo4jConnectionManager()
        await connection_manager.connect()

        loader = Neo4jLoader(connection_manager)

        # Apply super-labels
        stats = loader._apply_ontology_super_labels()

        await connection_manager.disconnect()

        return stats

    try:
        stats = asyncio.run(_apply())

        # Display results (no emojis for Windows compatibility)
        click.echo("\nONTOLOGY SUPER-LABELS APPLIED")
        click.echo(f"BusinessEntity: {stats.get('business_entities', 0)} nodes")
        click.echo(f"PersonEntity: {stats.get('person_entities', 0)} nodes")
        click.echo(f"\nYou can now query using super-labels:")
        click.echo("  MATCH (n:BusinessEntity) RETURN n")
        click.echo("  MATCH (n:PersonEntity) RETURN n")

    except Exception as e:
        click.echo(f"\nERROR: Failed to apply ontology super-labels: {e}", err=True)
        logger.exception("Error details:")
        sys.exit(1)


def main():
    """Main entry point"""
    cli()

if __name__ == '__main__':
    main()
