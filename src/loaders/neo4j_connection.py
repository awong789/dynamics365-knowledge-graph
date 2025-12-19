"""
Neo4j Connection Manager

This module provides a centralized connection manager for Neo4j operations,
including connection pooling, transaction management, and error handling.
"""

import asyncio
from contextlib import asynccontextmanager, contextmanager
from typing import Dict, Any, List, Optional, AsyncGenerator, Generator
from dataclasses import dataclass
import yaml
from pathlib import Path
from loguru import logger
from neo4j import GraphDatabase, Driver, Session, Transaction
from neo4j.exceptions import Neo4jError, TransientError, ServiceUnavailable
import time
import os
from dotenv import load_dotenv


@dataclass
class Neo4jConfig:
    """Neo4j configuration settings"""
    uri: str
    username: str
    password: str
    database: str
    max_pool_size: int = 50
    connection_timeout: int = 30
    max_lifetime: int = 3600
    query_timeout: int = 120
    batch_size: int = 1000


@dataclass
class ConnectionStats:
    """Connection statistics"""
    active_connections: int = 0
    total_queries: int = 0
    failed_queries: int = 0
    total_transactions: int = 0
    failed_transactions: int = 0
    connection_errors: int = 0
    last_error: Optional[str] = None
    last_error_time: Optional[str] = None


class Neo4jConnectionManager:
    """
    Manages Neo4j database connections with connection pooling,
    retry logic, and comprehensive error handling.
    """

    def __init__(self, config: Optional[Neo4jConfig] = None):
        """Initialize connection manager with configuration"""
        self.config = config or self._load_config()
        self.driver: Optional[Driver] = None
        self.stats = ConnectionStats()
        self._connection_lock = asyncio.Lock()
        self._is_connected = False

    def _load_config(self) -> Neo4jConfig:
        """Load Neo4j configuration from config.yaml"""
        load_dotenv()

        config_path = Path("config.yaml")
        if not config_path.exists():
            raise FileNotFoundError("config.yaml not found")

        with open(config_path, 'r') as file:
            content = file.read()

        # Replace environment variables
        import re
        def replace_env_var(match):
            var_name = match.group(1)
            default_value = match.group(2) if match.group(2) else ""
            return os.getenv(var_name, default_value)

        content = re.sub(r'\$\{([^:}]+)(?::([^}]*))?\}', replace_env_var, content)
        config_data = yaml.safe_load(content)

        neo4j_config = config_data['neo4j']
        pool_config = neo4j_config.get('connection_pool', {})
        query_config = neo4j_config.get('query', {})

        return Neo4jConfig(
            uri=neo4j_config['uri'],
            username=neo4j_config['username'],
            password=neo4j_config['password'],
            database=neo4j_config['database'],
            max_pool_size=pool_config.get('max_size', 50),
            connection_timeout=pool_config.get('connection_timeout', 30),
            max_lifetime=pool_config.get('max_lifetime', 3600),
            query_timeout=query_config.get('timeout', 120),
            batch_size=query_config.get('batch_size', 1000)
        )

    async def connect(self) -> bool:
        """Establish connection to Neo4j database"""
        async with self._connection_lock:
            if self._is_connected and self.driver:
                return True

            try:
                logger.info(f"Connecting to Neo4j at {self.config.uri}")

                # Create driver with connection pooling
                self.driver = GraphDatabase.driver(
                    self.config.uri,
                    auth=(self.config.username, self.config.password),
                    max_connection_pool_size=self.config.max_pool_size,
                    connection_timeout=self.config.connection_timeout,
                    max_connection_lifetime=self.config.max_lifetime
                )

                # Verify connectivity
                await self._verify_connectivity()

                self._is_connected = True
                logger.success(f"✔ Connected to Neo4j database: {self.config.database}")
                return True

            except Exception as e:
                self.stats.connection_errors += 1
                self.stats.last_error = str(e)
                self.stats.last_error_time = time.strftime('%Y-%m-%d %H:%M:%S')
                logger.error(f"✘ Failed to connect to Neo4j: {e}")
                return False

    async def _verify_connectivity(self):
        """Verify database connectivity with a simple query"""
        if not self.driver:
            raise ServiceUnavailable("No driver available")

        def _test_query(tx):
            result = tx.run("RETURN 'Connected successfully' as message, datetime() as timestamp")
            return result.single()

        with self.driver.session(database=self.config.database) as session:
            result = session.execute_read(_test_query)
            if not result:
                raise ServiceUnavailable("Could not verify database connectivity")

    async def disconnect(self):
        """Close connection to Neo4j database"""
        async with self._connection_lock:
            if self.driver:
                try:
                    self.driver.close()
                    logger.info("✔ Disconnected from Neo4j")
                except Exception as e:
                    logger.warning(f"Error during disconnect: {e}")
                finally:
                    self.driver = None
                    self._is_connected = False

    @contextmanager
    def session(self, **kwargs) -> Generator[Session, None, None]:
        """Get a Neo4j session with automatic cleanup"""
        if not self._is_connected or not self.driver:
            raise ServiceUnavailable("Not connected to Neo4j database")

        session = None
        try:
            session = self.driver.session(database=self.config.database, **kwargs)
            self.stats.active_connections += 1
            yield session
        except Exception as e:
            self.stats.connection_errors += 1
            self.stats.last_error = str(e)
            self.stats.last_error_time = time.strftime('%Y-%m-%d %H:%M:%S')
            logger.error(f"Session error: {e}")
            raise
        finally:
            if session:
                try:
                    session.close()
                    self.stats.active_connections = max(0, self.stats.active_connections - 1)
                except Exception as e:
                    logger.warning(f"Error closing session: {e}")

    def execute_query(self, query: str, parameters: Optional[Dict[str, Any]] = None,
                     retry_attempts: int = 3) -> List[Dict[str, Any]]:
        """
        Execute a single query with retry logic

        Args:
            query: Cypher query to execute
            parameters: Query parameters
            retry_attempts: Number of retry attempts for transient errors

        Returns:
            List of query results as dictionaries
        """
        parameters = parameters or {}

        for attempt in range(retry_attempts + 1):
            try:
                with self.session() as session:
                    def _execute_query(tx):
                        result = tx.run(query, parameters)
                        return [record.data() for record in result]

                    results = session.execute_read(_execute_query)
                    self.stats.total_queries += 1
                    return results

            except TransientError as e:
                if attempt < retry_attempts:
                    wait_time = 2 ** attempt  # Exponential backoff
                    logger.warning(f"Transient error on attempt {attempt + 1}, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
                    continue
                else:
                    self.stats.failed_queries += 1
                    raise
            except Exception as e:
                self.stats.failed_queries += 1
                logger.error(f"Query execution failed: {e}")
                raise

        return []  # Should never reach here

    def execute_write_query(self, query: str, parameters: Optional[Dict[str, Any]] = None,
                           retry_attempts: int = 3, return_data: bool = False) -> Dict[str, Any]:
        """
        Execute a write query with retry logic

        Args:
            query: Cypher write query to execute
            parameters: Query parameters
            retry_attempts: Number of retry attempts for transient errors
            return_data: If True, return both data and summary; if False, return only summary

        Returns:
            Query execution summary (and optionally data if return_data=True)
        """
        parameters = parameters or {}

        for attempt in range(retry_attempts + 1):
            try:
                with self.session() as session:
                    def _execute_write(tx):
                        result = tx.run(query, parameters)

                        if return_data:
                            # Get data before consuming
                            data = [record.data() for record in result]
                            summary = result.consume()
                            return {
                                'data': data,
                                'nodes_created': summary.counters.nodes_created,
                                'nodes_deleted': summary.counters.nodes_deleted,
                                'relationships_created': summary.counters.relationships_created,
                                'relationships_deleted': summary.counters.relationships_deleted,
                                'properties_set': summary.counters.properties_set,
                                'query_time': summary.result_available_after + summary.result_consumed_after
                            }
                        else:
                            summary = result.consume()
                            return {
                                'nodes_created': summary.counters.nodes_created,
                                'nodes_deleted': summary.counters.nodes_deleted,
                                'relationships_created': summary.counters.relationships_created,
                                'relationships_deleted': summary.counters.relationships_deleted,
                                'properties_set': summary.counters.properties_set,
                                'query_time': summary.result_available_after + summary.result_consumed_after
                            }

                    result = session.execute_write(_execute_write)
                    self.stats.total_queries += 1
                    return result

            except TransientError as e:
                if attempt < retry_attempts:
                    wait_time = 2 ** attempt  # Exponential backoff
                    logger.warning(f"Transient error on attempt {attempt + 1}, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
                    continue
                else:
                    self.stats.failed_queries += 1
                    raise
            except Exception as e:
                self.stats.failed_queries += 1
                logger.error(f"Write query execution failed: {e}")
                raise

        return {}  # Should never reach here

    def execute_batch_write(self, queries: List[str], parameters_list: List[Dict[str, Any]],
                           retry_attempts: int = 3) -> List[Dict[str, Any]]:
        """
        Execute multiple write queries in a single transaction

        Args:
            queries: List of Cypher write queries
            parameters_list: List of parameter dictionaries for each query
            retry_attempts: Number of retry attempts for transient errors

        Returns:
            List of execution summaries for each query
        """
        if len(queries) != len(parameters_list):
            raise ValueError("Number of queries must match number of parameter sets")

        for attempt in range(retry_attempts + 1):
            try:
                with self.session() as session:
                    def _execute_batch(tx):
                        results = []
                        for query, params in zip(queries, parameters_list):
                            result = tx.run(query, params)
                            summary = result.consume()
                            results.append({
                                'nodes_created': summary.counters.nodes_created,
                                'nodes_deleted': summary.counters.nodes_deleted,
                                'relationships_created': summary.counters.relationships_created,
                                'relationships_deleted': summary.counters.relationships_deleted,
                                'properties_set': summary.counters.properties_set,
                                'query_time': summary.result_available_after + summary.result_consumed_after
                            })
                        return results

                    results = session.execute_write(_execute_batch)
                    self.stats.total_queries += len(queries)
                    self.stats.total_transactions += 1
                    return results

            except TransientError as e:
                if attempt < retry_attempts:
                    wait_time = 2 ** attempt  # Exponential backoff
                    logger.warning(f"Transient error on attempt {attempt + 1}, retrying in {wait_time}s: {e}")
                    time.sleep(wait_time)
                    continue
                else:
                    self.stats.failed_queries += len(queries)
                    self.stats.failed_transactions += 1
                    raise
            except Exception as e:
                self.stats.failed_queries += len(queries)
                self.stats.failed_transactions += 1
                logger.error(f"Batch write execution failed: {e}")
                raise

        return []  # Should never reach here

    def get_stats(self) -> ConnectionStats:
        """Get connection statistics"""
        return self.stats

    def is_connected(self) -> bool:
        """Check if connected to database"""
        return self._is_connected and self.driver is not None

    async def __aenter__(self):
        """Async context manager entry"""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.disconnect()