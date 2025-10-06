"""
File Management Utilities

This module provides utilities for managing extracted data files,
including directory organization, file naming, and metadata handling.
"""

import os
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from loguru import logger

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    logger.warning("Pandas not available - falling back to JSON storage")


@dataclass
class ExtractionRun:
    """Metadata for an extraction run"""
    run_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    mode: str = 'full'  # full, incremental
    entity_filter: Optional[str] = None
    status: str = 'running'  # running, completed, failed
    total_records: int = 0
    total_batches: int = 0
    entities_processed: List[str] = None
    errors: List[str] = None
    
    def __post_init__(self):
        if self.entities_processed is None:
            self.entities_processed = []
        if self.errors is None:
            self.errors = []


@dataclass
class EntityBatch:
    """Metadata for an entity batch file"""
    entity_name: str
    batch_number: int
    record_count: int
    file_path: str
    file_size_bytes: int
    created_at: datetime
    data_quality_score: Optional[float] = None


@dataclass
class EntitySummary:
    """Summary metadata for an entity extraction"""
    entity_name: str
    total_records: int
    total_batches: int
    total_size_bytes: int
    avg_data_quality_score: float
    extraction_duration_seconds: float
    first_batch_time: datetime
    last_batch_time: datetime
    batches: List[EntityBatch]


class FileManager:
    """Manages file storage for extracted D365 data"""
    
    def __init__(self, base_output_dir: str = "output/extract"):
        """Initialize file manager with base output directory"""
        self.base_output_dir = Path(base_output_dir)
        self.current_run_dir: Optional[Path] = None
        self.current_run: Optional[ExtractionRun] = None
        
        # Ensure base directory exists
        self.base_output_dir.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"FileManager initialized with base directory: {self.base_output_dir}")
    
    def start_extraction_run(
        self, 
        mode: str = 'full', 
        entity_filter: Optional[str] = None
    ) -> str:
        """Start a new extraction run and create directory structure"""
        
        # Generate run ID with timestamp
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        run_id = f"{mode}_{timestamp}"
        if entity_filter:
            run_id = f"{entity_filter}_{run_id}"
        
        # Create run directory
        self.current_run_dir = self.base_output_dir / run_id
        self.current_run_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize run metadata
        self.current_run = ExtractionRun(
            run_id=run_id,
            start_time=datetime.now(),
            mode=mode,
            entity_filter=entity_filter
        )
        
        # Save initial metadata
        self._save_run_metadata()
        
        logger.info(f"Started extraction run: {run_id}")
        logger.info(f"Output directory: {self.current_run_dir}")
        
        return run_id
    
    def get_entity_dir(self, entity_name: str) -> Path:
        """Get or create directory for specific entity"""
        if not self.current_run_dir:
            raise ValueError("No active extraction run. Call start_extraction_run() first.")
        
        entity_dir = self.current_run_dir / entity_name
        entity_dir.mkdir(exist_ok=True)
        return entity_dir
    
    def save_batch(
        self,
        entity_name: str,
        batch_number: int,
        records: List[Dict[str, Any]],
        output_format: str = "jsonl"
    ) -> EntityBatch:
        """Save a batch of records in the specified format"""

        if not records:
            logger.warning(f"No records to save for {entity_name} batch {batch_number}")
            return None

        # Get entity directory
        entity_dir = self.get_entity_dir(entity_name)

        try:
            if output_format.lower() == "parquet" and PANDAS_AVAILABLE:
                # Use Parquet format with pandas
                filename = f"batch_{batch_number:03d}.parquet"
                file_path = entity_dir / filename

                # Convert to DataFrame and save as Parquet
                df = pd.DataFrame(records)
                df = self._optimize_dataframe_dtypes(df)
                df.to_parquet(
                    file_path,
                    engine='pyarrow',
                    compression='snappy',
                    index=False
                )
                format_type = "Parquet"

            elif output_format.lower() == "jsonl":
                # JSONL format (default)
                filename = f"batch_{batch_number:03d}.jsonl"
                file_path = entity_dir / filename

                with open(file_path, 'w', encoding='utf-8') as f:
                    for record in records:
                        json.dump(record, f, separators=(',', ':'), default=str)
                        f.write('\n')
                format_type = "JSONL"

            elif output_format.lower() == "json":
                # JSON format
                filename = f"batch_{batch_number:03d}.json"
                file_path = entity_dir / filename

                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(records, f, indent=None, separators=(',', ':'), default=str)
                format_type = "JSON"

            else:
                # Fallback to JSONL
                filename = f"batch_{batch_number:03d}.jsonl"
                file_path = entity_dir / filename

                with open(file_path, 'w', encoding='utf-8') as f:
                    for record in records:
                        json.dump(record, f, separators=(',', ':'), default=str)
                        f.write('\n')
                format_type = "JSONL"

            # Get file size
            file_size = file_path.stat().st_size

            # Calculate data quality score
            quality_scores = [r.get('data_quality_score', 0.0) for r in records]
            avg_quality_score = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0

            # Create batch metadata
            batch_metadata = EntityBatch(
                entity_name=entity_name,
                batch_number=batch_number,
                record_count=len(records),
                file_path=str(file_path),
                file_size_bytes=file_size,
                created_at=datetime.now(),
                data_quality_score=avg_quality_score
            )

            logger.info(
                f"Saved {entity_name} batch {batch_number} ({format_type}): "
                f"{len(records)} records, {file_size:,} bytes, "
                f"quality score: {avg_quality_score:.1f}"
            )

            return batch_metadata

        except Exception as e:
            logger.error(f"Failed to save {entity_name} batch {batch_number}: {str(e)}")
            raise

    def save_batch_to_parquet(
        self,
        entity_name: str,
        batch_number: int,
        records: List[Dict[str, Any]]
    ) -> EntityBatch:
        """Save a batch of records to Parquet file (or JSON if pandas unavailable) - Legacy method"""
        
        if not records:
            logger.warning(f"No records to save for {entity_name} batch {batch_number}")
            return None
        
        # Get entity directory
        entity_dir = self.get_entity_dir(entity_name)
        
        try:
            if PANDAS_AVAILABLE:
                # Use Parquet format with pandas
                filename = f"batch_{batch_number:03d}.parquet"
                file_path = entity_dir / filename
                
                # Convert to DataFrame and save as Parquet
                df = pd.DataFrame(records)
                
                # Optimize data types for storage
                df = self._optimize_dataframe_dtypes(df)
                
                df.to_parquet(
                    file_path,
                    engine='pyarrow',
                    compression='snappy',
                    index=False
                )
                
            else:
                # Fallback to JSON format
                filename = f"batch_{batch_number:03d}.json"
                file_path = entity_dir / filename
                
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(records, f, indent=None, separators=(',', ':'), default=str)
            
            # Get file size
            file_size = file_path.stat().st_size
            
            # Calculate data quality score
            quality_scores = [r.get('data_quality_score', 0.0) for r in records]
            avg_quality_score = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0
            
            # Create batch metadata
            batch_metadata = EntityBatch(
                entity_name=entity_name,
                batch_number=batch_number,
                record_count=len(records),
                file_path=str(file_path),
                file_size_bytes=file_size,
                created_at=datetime.now(),
                data_quality_score=avg_quality_score
            )
            
            format_type = "Parquet" if PANDAS_AVAILABLE else "JSON"
            logger.info(
                f"Saved {entity_name} batch {batch_number} ({format_type}): "
                f"{len(records)} records, {file_size:,} bytes, "
                f"quality score: {avg_quality_score:.1f}"
            )
            
            return batch_metadata
            
        except Exception as e:
            logger.error(f"Failed to save {entity_name} batch {batch_number}: {str(e)}")
            raise
    
    def _optimize_dataframe_dtypes(self, df) -> object:
        """Optimize DataFrame data types for storage efficiency"""
        if not PANDAS_AVAILABLE:
            return df
            
        # Convert object columns to category where appropriate
        for col in df.columns:
            if df[col].dtype == 'object':
                # If column has limited unique values, convert to category
                unique_ratio = df[col].nunique() / len(df)
                if unique_ratio < 0.1 and df[col].nunique() < 1000:
                    df[col] = df[col].astype('category')
                    
        # Convert datetime strings to proper datetime
        datetime_columns = [col for col in df.columns if 'date' in col.lower() or col.endswith('on')]
        for col in datetime_columns:
            if df[col].dtype == 'object':
                try:
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                except:
                    pass  # Keep as object if conversion fails
        
        # Convert boolean-like strings
        for col in df.columns:
            if df[col].dtype == 'object':
                unique_vals = df[col].dropna().unique()
                if len(unique_vals) <= 2 and all(str(v).lower() in ['true', 'false', '0', '1', 'yes', 'no'] for v in unique_vals):
                    df[col] = df[col].map({'true': True, 'false': False, '1': True, '0': False, 'yes': True, 'no': False})
        
        return df
    
    def save_entity_summary(
        self,
        entity_name: str,
        batches: List[EntityBatch],
        extraction_duration: float
    ) -> EntitySummary:
        """Save summary metadata for an entity"""
        
        if not batches:
            logger.warning(f"No batches to summarize for {entity_name}")
            return None
        
        # Calculate summary statistics
        total_records = sum(b.record_count for b in batches)
        total_size = sum(b.file_size_bytes for b in batches)
        avg_quality_score = sum(b.data_quality_score or 0 for b in batches) / len(batches)
        
        summary = EntitySummary(
            entity_name=entity_name,
            total_records=total_records,
            total_batches=len(batches),
            total_size_bytes=total_size,
            avg_data_quality_score=avg_quality_score,
            extraction_duration_seconds=extraction_duration,
            first_batch_time=batches[0].created_at,
            last_batch_time=batches[-1].created_at,
            batches=batches
        )
        
        # Save summary to JSON
        entity_dir = self.get_entity_dir(entity_name)
        summary_file = entity_dir / "summary.json"
        
        with open(summary_file, 'w') as f:
            json.dump(asdict(summary), f, indent=2, default=str)
        
        logger.info(
            f"Saved {entity_name} summary: "
            f"{total_records:,} records in {len(batches)} batches, "
            f"{total_size:,} bytes total"
        )
        
        return summary
    
    def update_run_progress(
        self,
        entity_name: str,
        records_processed: int,
        batches_processed: int
    ):
        """Update extraction run progress"""
        if not self.current_run:
            return
        
        if entity_name not in self.current_run.entities_processed:
            self.current_run.entities_processed.append(entity_name)
        
        self.current_run.total_records += records_processed
        self.current_run.total_batches += batches_processed
        
        # Save updated metadata
        self._save_run_metadata()
    
    def finish_extraction_run(self, status: str = 'completed', error_message: Optional[str] = None):
        """Finish the extraction run and save final metadata"""
        if not self.current_run:
            logger.warning("No active extraction run to finish")
            return
        
        self.current_run.end_time = datetime.now()
        self.current_run.status = status
        
        if error_message:
            self.current_run.errors.append(error_message)
        
        # Save final metadata
        self._save_run_metadata()
        
        duration = (self.current_run.end_time - self.current_run.start_time).total_seconds()
        
        logger.info(
            f"Finished extraction run {self.current_run.run_id}: "
            f"{status}, {self.current_run.total_records:,} records, "
            f"{duration:.1f}s duration"
        )
        
        # Reset current run
        self.current_run = None
        self.current_run_dir = None
    
    def _save_run_metadata(self):
        """Save extraction run metadata to file"""
        if not self.current_run or not self.current_run_dir:
            return
        
        metadata_file = self.current_run_dir / "metadata.json"
        
        with open(metadata_file, 'w') as f:
            json.dump(asdict(self.current_run), f, indent=2, default=str)
    
    def load_batch_from_parquet(self, file_path: str):
        """Load a batch file back into a DataFrame or list of records"""
        try:
            if PANDAS_AVAILABLE and file_path.endswith('.parquet'):
                df = pd.read_parquet(file_path)
                logger.debug(f"Loaded batch from {file_path}: {len(df)} records")
                return df
            else:
                # Load JSON file
                json_path = file_path.replace('.parquet', '.json')
                with open(json_path, 'r', encoding='utf-8') as f:
                    records = json.load(f)
                logger.debug(f"Loaded batch from {json_path}: {len(records)} records")
                return records
        except Exception as e:
            logger.error(f"Failed to load batch from {file_path}: {str(e)}")
            raise
    
    def get_extraction_runs(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get list of recent extraction runs"""
        runs = []
        
        for run_dir in sorted(self.base_output_dir.iterdir(), reverse=True):
            if run_dir.is_dir():
                metadata_file = run_dir / "metadata.json"
                if metadata_file.exists():
                    try:
                        with open(metadata_file) as f:
                            metadata = json.load(f)
                        runs.append(metadata)
                        
                        if len(runs) >= limit:
                            break
                    except Exception as e:
                        logger.warning(f"Failed to load metadata from {metadata_file}: {str(e)}")
        
        return runs
    
    def cleanup_old_runs(self, keep_days: int = 7):
        """Clean up extraction runs older than specified days"""
        import shutil
        from datetime import timedelta
        
        cutoff_date = datetime.now() - timedelta(days=keep_days)
        cleaned_count = 0
        
        for run_dir in self.base_output_dir.iterdir():
            if run_dir.is_dir():
                # Try to parse timestamp from directory name
                try:
                    # Extract timestamp part from directory name
                    timestamp_part = run_dir.name.split('_')[-2] + '_' + run_dir.name.split('_')[-1]
                    run_date = datetime.strptime(timestamp_part, "%Y-%m-%d_%H%M%S")
                    
                    if run_date < cutoff_date:
                        logger.info(f"Cleaning up old run: {run_dir.name}")
                        shutil.rmtree(run_dir)
                        cleaned_count += 1
                        
                except (ValueError, IndexError):
                    # Skip directories that don't match expected naming pattern
                    logger.debug(f"Skipping directory with unexpected format: {run_dir.name}")
        
        logger.info(f"Cleaned up {cleaned_count} old extraction runs")
        return cleaned_count