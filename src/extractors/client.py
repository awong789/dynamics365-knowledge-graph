"""
D365 Client Wrapper

This module provides a wrapper class for interacting with Microsoft Dynamics 365
Dataverse Web API, handling authentication, rate limiting, and common operations.
"""

import asyncio
import time
from typing import Dict, Any, Optional, List, Union, AsyncGenerator
from urllib.parse import urljoin, quote
import json
from dataclasses import dataclass
from enum import Enum
import aiohttp
import msal
from loguru import logger

from ..utils.connectivity import load_config


class RequestMethod(Enum):
    """HTTP request methods"""
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"


@dataclass
class RequestResult:
    """Result of a D365 API request"""
    success: bool
    status_code: int
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    headers: Optional[Dict[str, str]] = None


class RateLimiter:
    """Rate limiter for D365 API requests"""
    
    def __init__(self, requests_per_minute: int = 6000):
        self.requests_per_minute = requests_per_minute
        self.min_interval = 60.0 / requests_per_minute  # seconds between requests
        self.last_request_time = 0.0
        self.request_count = 0
        self.window_start = time.time()
    
    async def wait_if_needed(self):
        """Wait if necessary to respect rate limits"""
        current_time = time.time()
        
        # Reset window if needed (every minute)
        if current_time - self.window_start >= 60.0:
            self.request_count = 0
            self.window_start = current_time
        
        # Check if we've hit the rate limit
        if self.request_count >= self.requests_per_minute:
            wait_time = 60.0 - (current_time - self.window_start)
            if wait_time > 0:
                logger.warning(f"Rate limit reached, waiting {wait_time:.2f} seconds")
                await asyncio.sleep(wait_time)
                # Reset after waiting
                self.request_count = 0
                self.window_start = time.time()
        
        # Ensure minimum interval between requests
        time_since_last = current_time - self.last_request_time
        if time_since_last < self.min_interval:
            wait_time = self.min_interval - time_since_last
            await asyncio.sleep(wait_time)
        
        self.last_request_time = time.time()
        self.request_count += 1


class D365Client:
    """D365 Dataverse Web API Client"""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """Initialize D365 client with configuration"""
        self.config = config or load_config()
        self.d365_config = self.config['d365']
        
        # API configuration
        self.base_url = self.d365_config['url'].rstrip('/')
        self.api_version = self.d365_config.get('api_version', 'v9.2')
        self.api_base = f"{self.base_url}/api/data/{self.api_version}/"
        
        # Authentication configuration
        self.client_id = self.d365_config['client_id']
        self.client_secret = self.d365_config['client_secret']
        self.authority = self.d365_config['authority']
        self.scope = self.d365_config['scope']
        
        # Rate limiting
        rate_limit = self.d365_config.get('rate_limit', 6000)
        self.rate_limiter = RateLimiter(rate_limit)
        
        # Request configuration
        self.timeout = self.d365_config.get('timeout', 30)
        self.max_retries = self.d365_config.get('max_retries', 3)
        
        # Session and authentication
        self._session: Optional[aiohttp.ClientSession] = None
        self._access_token: Optional[str] = None
        self._token_expires_at: float = 0.0
        
        logger.info(f"Initialized D365 client for: {self.base_url}")
    
    async def __aenter__(self):
        """Async context manager entry"""
        await self._ensure_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.close()
    
    async def _ensure_session(self):
        """Ensure HTTP session is created"""
        if not self._session:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
    
    async def close(self):
        """Close HTTP session"""
        if self._session:
            await self._session.close()
            self._session = None

    def _pluralize_entity_name(self, entity_name: str) -> str:
        """
        Pluralize D365 entity name for Web API endpoint.

        Handles special pluralization rules:
        - Entity names ending in 'y' become 'ies' (e.g., activityparty -> activityparties)
        - Most other entities just add 's' (e.g., account -> accounts)

        Args:
            entity_name: Singular entity name (e.g., 'account', 'activityparty')

        Returns:
            Pluralized entity name for API endpoint
        """
        if not entity_name:
            return entity_name

        # Handle special case: entity names ending in 'y'
        if entity_name.endswith('y'):
            # Check if the letter before 'y' is a consonant
            if len(entity_name) > 1 and entity_name[-2] not in 'aeiou':
                return entity_name[:-1] + 'ies'

        # Handle entity names ending in 's', 'x', 'z', 'ch', 'sh'
        if entity_name.endswith(('s', 'x', 'z')) or entity_name.endswith(('ch', 'sh')):
            return entity_name + 'es'

        # Default: just add 's'
        return entity_name + 's'

    async def _get_access_token(self) -> str:
        """Get valid access token, refreshing if necessary"""
        current_time = time.time()
        
        # Check if token is still valid (with 5-minute buffer)
        if self._access_token and current_time < (self._token_expires_at - 300):
            return self._access_token
        
        logger.info("Acquiring new D365 access token...")
        
        try:
            # Create MSAL confidential client app
            app = msal.ConfidentialClientApplication(
                self.client_id,
                authority=self.authority,
                client_credential=self.client_secret,
            )
            
            # Acquire token for the resource
            scopes = [self.scope]
            result = app.acquire_token_for_client(scopes=scopes)
            
            if "access_token" in result:
                self._access_token = result["access_token"]
                # MSAL returns expires_in as seconds from now
                expires_in = result.get("expires_in", 3600)
                self._token_expires_at = current_time + expires_in
                
                logger.success("✔ Successfully acquired D365 access token")
                return self._access_token
            else:
                error_msg = f"Failed to acquire token: {result.get('error_description', 'Unknown error')}"
                logger.error(error_msg)
                raise Exception(error_msg)
                
        except Exception as e:
            error_msg = f"Token acquisition failed: {str(e)}"
            logger.error(error_msg)
            raise Exception(error_msg)
    
    async def _make_request(
        self,
        method: RequestMethod,
        endpoint: str,
        data: Optional[Dict[str, Any]] = None,
        params: Optional[Dict[str, str]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> RequestResult:
        """Make HTTP request to D365 API with retry logic"""
        
        await self._ensure_session()
        
        # Build URL
        if endpoint.startswith('http'):
            url = endpoint
        else:
            url = urljoin(self.api_base, endpoint.lstrip('/'))
        
        # Prepare headers
        request_headers = {
            'Content-Type': 'application/json',
            'OData-MaxVersion': '4.0',
            'OData-Version': '4.0',
            'Accept': 'application/json',
            'Prefer': 'return=representation'  # Return created/updated records
        }
        
        if headers:
            # Handle Prefer header specially to combine preferences
            if 'Prefer' in headers and 'Prefer' in request_headers:
                # Combine prefer headers with comma separation
                existing_prefer = request_headers['Prefer']
                new_prefer = headers['Prefer']
                request_headers['Prefer'] = f"{existing_prefer},{new_prefer}"
                # Remove from headers dict to avoid double-processing
                headers_copy = headers.copy()
                del headers_copy['Prefer']
                request_headers.update(headers_copy)
            else:
                request_headers.update(headers)
        
        # Add authorization header
        token = await self._get_access_token()
        request_headers['Authorization'] = f'Bearer {token}'
        
        # Prepare request body
        json_data = None
        if data and method in [RequestMethod.POST, RequestMethod.PUT, RequestMethod.PATCH]:
            json_data = data
        
        # Apply rate limiting
        await self.rate_limiter.wait_if_needed()
        
        # Make request with retry logic
        last_exception = None
        for attempt in range(self.max_retries + 1):
            try:
                logger.debug(f"Making {method.value} request to: {url} (attempt {attempt + 1})")
                
                async with self._session.request(
                    method.value,
                    url,
                    json=json_data,
                    params=params,
                    headers=request_headers
                ) as response:
                    
                    response_headers = dict(response.headers)
                    response_text = await response.text()
                    
                    # Try to parse JSON response
                    try:
                        response_data = json.loads(response_text) if response_text else None
                    except json.JSONDecodeError:
                        response_data = {"raw_response": response_text}
                    
                    if response.status >= 200 and response.status < 300:
                        logger.debug(f"Request successful: {response.status}")
                        return RequestResult(
                            success=True,
                            status_code=response.status,
                            data=response_data,
                            headers=response_headers
                        )
                    else:
                        error_msg = f"Request failed with status {response.status}"
                        if response_data and 'error' in response_data:
                            error_details = response_data['error']
                            error_msg += f": {error_details.get('message', 'Unknown error')}"
                        
                        logger.error(f"{error_msg}")
                        
                        # Don't retry client errors (4xx), only server errors (5xx)
                        if response.status >= 400 and response.status < 500:
                            return RequestResult(
                                success=False,
                                status_code=response.status,
                                error=error_msg,
                                data=response_data,
                                headers=response_headers
                            )
                        
                        # Server error - will retry
                        last_exception = Exception(error_msg)
                        
            except Exception as e:
                last_exception = e
                logger.warning(f"Request attempt {attempt + 1} failed: {str(e)}")
            
            # Wait before retry (exponential backoff)
            if attempt < self.max_retries:
                wait_time = (2 ** attempt) * 1.0  # 1, 2, 4 seconds
                logger.info(f"Retrying in {wait_time} seconds...")
                await asyncio.sleep(wait_time)
        
        # All retries failed
        error_msg = f"Request failed after {self.max_retries + 1} attempts"
        if last_exception:
            error_msg += f": {str(last_exception)}"
        
        logger.error(error_msg)
        return RequestResult(
            success=False,
            status_code=500,
            error=error_msg
        )
    
    async def get(
        self,
        endpoint: str,
        params: Optional[Dict[str, str]] = None,
        headers: Optional[Dict[str, str]] = None
    ) -> RequestResult:
        """Make GET request"""
        return await self._make_request(RequestMethod.GET, endpoint, params=params, headers=headers)
    
    async def post(
        self,
        endpoint: str,
        data: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None
    ) -> RequestResult:
        """Make POST request"""
        return await self._make_request(RequestMethod.POST, endpoint, data=data, headers=headers)
    
    async def patch(
        self,
        endpoint: str,
        data: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None
    ) -> RequestResult:
        """Make PATCH request"""
        return await self._make_request(RequestMethod.PATCH, endpoint, data=data, headers=headers)
    
    async def delete(
        self,
        endpoint: str,
        headers: Optional[Dict[str, str]] = None
    ) -> RequestResult:
        """Make DELETE request"""
        return await self._make_request(RequestMethod.DELETE, endpoint, headers=headers)
    
    async def get_entity_records(
        self,
        entity_name: str,
        select_fields: Optional[List[str]] = None,
        expand_fields: Optional[List[str]] = None,
        filter_query: Optional[str] = None,
        order_by: Optional[str] = None,
        top: Optional[int] = None,
        page_size: Optional[int] = None
    ) -> RequestResult:
        """Get records from a specific entity with OData query options"""

        # Build query parameters
        params = {}

        if select_fields:
            params['$select'] = ','.join(select_fields)

        if expand_fields:
            params['$expand'] = ','.join(expand_fields)

        if filter_query:
            params['$filter'] = filter_query

        if order_by:
            params['$orderby'] = order_by

        if top is not None:
            params['$top'] = str(top)

        # Prepare headers for page size preference and OData annotations
        headers = {}
        prefer_directives = []

        # Request OData annotations for lookup fields (entity type metadata)
        prefer_directives.append('odata.include-annotations="Microsoft.Dynamics.CRM.lookuplogicalname"')

        if page_size is not None:
            # Use Prefer header for page size (max 5000)
            page_size = min(page_size, 5000)
            prefer_directives.append(f'odata.maxpagesize={page_size}')

        # Combine multiple Prefer directives with comma
        if prefer_directives:
            headers['Prefer'] = ','.join(prefer_directives)

        # Make request
        endpoint = self._pluralize_entity_name(entity_name)
        return await self.get(endpoint, params=params, headers=headers)
    
    async def get_entity_record(
        self,
        entity_name: str,
        record_id: str,
        select_fields: Optional[List[str]] = None
    ) -> RequestResult:
        """Get a specific record by ID"""

        params = {}
        if select_fields:
            params['$select'] = ','.join(select_fields)

        endpoint = f"{self._pluralize_entity_name(entity_name)}({record_id})"
        return await self.get(endpoint, params=params)
    
    async def get_all_records_paginated(
        self,
        entity_name: str,
        select_fields: Optional[List[str]] = None,
        expand_fields: Optional[List[str]] = None,
        filter_query: Optional[str] = None,
        order_by: Optional[str] = None,
        batch_size: int = 1000
    ) -> AsyncGenerator[List[Dict[str, Any]], None]:
        """Get all records for an entity using proper Dataverse pagination with @odata.nextLink"""
        
        total_processed = 0
        next_link = None
        page_number = 1
        
        # Ensure we have a deterministic ordering for consistent pagination
        # Use primary key if no ordering is specified
        effective_order_by = order_by
        if not effective_order_by:
            primary_key = f"{entity_name}id"  # Most D365 entities use entityname + "id"
            effective_order_by = primary_key
            logger.debug(f"No ordering specified, using primary key: {primary_key}")
        else:
            logger.debug(f"Using specified ordering: {effective_order_by}")
        
        while True:
            if next_link:
                # Use the exact @odata.nextLink URL provided by D365
                logger.debug(f"Fetching {entity_name} records page {page_number} using nextLink")
                result = await self._make_request(RequestMethod.GET, next_link)
            else:
                # First page - use normal query
                logger.debug(f"Fetching {entity_name} records page {page_number} (batch_size={batch_size})")
                result = await self.get_entity_records(
                    entity_name=entity_name,
                    select_fields=select_fields,
                    expand_fields=expand_fields,
                    filter_query=filter_query,
                    order_by=effective_order_by,
                    page_size=batch_size  # Use page_size parameter with Prefer header
                )
            
            if not result.success:
                logger.error(f"Failed to fetch {entity_name} records on page {page_number}: {result.error}")
                break
            
            # Extract records from response
            records = result.data.get('value', []) if result.data else []
            
            if not records:
                logger.info(f"No more {entity_name} records to process (page {page_number})")
                break
            
            total_processed += len(records)
            logger.info(f"Retrieved {len(records)} {entity_name} records on page {page_number} (total: {total_processed})")
            
            yield records
            
            # Check for next page using @odata.nextLink
            next_link = result.data.get('@odata.nextLink') if result.data else None
            
            if not next_link:
                logger.info(f"Reached end of {entity_name} records - no @odata.nextLink found")
                break
            
            page_number += 1
            
            # Safety check to prevent infinite loops
            if page_number > 10000:  # Configurable limit
                logger.warning(f"Reached maximum page limit (10000) for {entity_name}, stopping pagination")
                break
    
    async def get_entity_metadata(self, entity_name: str) -> RequestResult:
        """Get metadata for a specific entity"""
        endpoint = f"$metadata?$filter=Name eq '{entity_name}'"
        return await self.get(endpoint)
    
    async def test_connection(self) -> RequestResult:
        """Test connection to D365 API"""
        logger.info("Testing D365 API connection...")
        
        try:
            result = await self.get("WhoAmI")
            if result.success:
                user_info = result.data
                user_id = user_info.get('UserId', 'Unknown')
                business_unit_id = user_info.get('BusinessUnitId', 'Unknown')
                
                logger.success(f"✔ D365 connection successful! User: {user_id}, Business Unit: {business_unit_id}")
                return result
            else:
                logger.error(f"✘ D365 connection failed: {result.error}")
                return result
                
        except Exception as e:
            error_msg = f"Connection test failed: {str(e)}"
            logger.error(error_msg)
            return RequestResult(success=False, status_code=500, error=error_msg)