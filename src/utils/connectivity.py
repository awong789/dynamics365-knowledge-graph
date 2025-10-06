"""
Connectivity verification utilities for D365 and Neo4j
"""

import os
import yaml
from typing import Dict, Any, Tuple
from pathlib import Path
from loguru import logger
from neo4j import GraphDatabase
import requests
from urllib.parse import urlparse
import msal
from dotenv import load_dotenv


def load_config() -> Dict[str, Any]:
    """Load configuration from config.yaml with environment variable substitution"""
    # Load environment variables from .env file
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
    
    return yaml.safe_load(content)


def test_neo4j_connectivity() -> Tuple[bool, str]:
    """Test Neo4j database connectivity"""
    try:
        config = load_config()
        neo4j_config = config['neo4j']
        
        uri = neo4j_config['uri']
        username = neo4j_config['username']
        password = neo4j_config['password']
        database = neo4j_config['database']
        
        logger.info(f"Testing Neo4j connection to: {uri}")
        
        # Create driver
        driver = GraphDatabase.driver(uri, auth=(username, password))
        
        # Verify connectivity
        with driver.session(database=database) as session:
            # Run a simple query to test connection
            result = session.run("RETURN 'Connection successful' as message, datetime() as timestamp")
            record = result.single()
            
            if record:
                message = f"✔ Neo4j connection successful! Message: {record['message']}, Time: {record['timestamp']}"
                logger.success(message)
                
                # Get Neo4j version info
                version_result = session.run("CALL dbms.components() YIELD name, versions RETURN name, versions[0] as version")
                for component in version_result:
                    logger.info(f"Neo4j component: {component['name']} v{component['version']}")
                
                driver.close()
                return True, message
            else:
                error_msg = "✘ Neo4j connection failed: No response from database"
                logger.error(error_msg)
                driver.close()
                return False, error_msg
                
    except Exception as e:
        error_msg = f"✘ Neo4j connection failed: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def parse_dataverse_connection_string(connection_string: str) -> Dict[str, str]:
    """Parse Dataverse connection string into components"""
    components = {}
    
    # Split by semicolon and parse key=value pairs
    for part in connection_string.split(';'):
        if '=' in part:
            key, value = part.split('=', 1)
            components[key.strip().lower()] = value.strip()
    
    return components


def get_d365_access_token(client_id: str, client_secret: str, authority: str, scope: str) -> Tuple[bool, str]:
    """Get access token for D365 using MSAL"""
    try:
        # Create MSAL confidential client app
        app = msal.ConfidentialClientApplication(
            client_id,
            authority=authority,
            client_credential=client_secret,
        )
        
        # Acquire token for the resource
        scopes = [scope]
        result = app.acquire_token_for_client(scopes=scopes)
        
        if "access_token" in result:
            logger.success("✔ Successfully acquired D365 access token")
            return True, result["access_token"]
        else:
            error_msg = f"✘ Failed to acquire token: {result.get('error_description', 'Unknown error')}"
            logger.error(error_msg)
            return False, error_msg
            
    except Exception as e:
        error_msg = f"✘ Token acquisition failed: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def test_d365_connectivity() -> Tuple[bool, str]:
    """Test D365 Dataverse connectivity"""
    try:
        config = load_config()
        d365_config = config['d365']
        
        # Prefer individual D365 configuration parameters over connection string
        if all(key in d365_config for key in ['url', 'client_id', 'client_secret', 'authority', 'scope']):
            logger.info("Using individual D365 configuration parameters")
            url = d365_config['url'].rstrip('/')
            client_id = d365_config['client_id']
            client_secret = d365_config['client_secret']
            authority = d365_config['authority']
            scope = d365_config['scope']
            
        elif 'connection_string' in d365_config and d365_config['connection_string']:
            logger.info("Using Dataverse connection string")
            conn_components = parse_dataverse_connection_string(d365_config['connection_string'])
            
            url = conn_components.get('url', '').rstrip('/')
            client_id = conn_components.get('clientid')
            client_secret = conn_components.get('clientsecret')
            
            # Default values for authority and scope when using connection string
            authority = "https://login.microsoftonline.com/common"
            scope = f"{url}/.default"
            
        else:
            error_msg = "✘ Missing required D365 configuration parameters (individual config or connection string)"
            logger.error(error_msg)
            return False, error_msg
        
        if not all([url, client_id, client_secret, authority, scope]):
            error_msg = "✘ Missing required D365 configuration parameters"
            logger.error(error_msg)
            return False, error_msg
        
        logger.info(f"Testing D365 connection to: {url}")
        
        # Get access token
        token_success, token_or_error = get_d365_access_token(client_id, client_secret, authority, scope)
        if not token_success:
            return False, token_or_error
        
        access_token = token_or_error
        
        # Test API connectivity with a simple query
        api_version = d365_config.get('api_version', 'v9.2')
        test_url = f"{url}/api/data/{api_version}/WhoAmI"
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json',
            'OData-MaxVersion': '4.0',
            'OData-Version': '4.0'
        }
        
        logger.info(f"Making test request to: {test_url}")
        response = requests.get(test_url, headers=headers, timeout=30)
        
        if response.status_code == 200:
            user_info = response.json()
            user_id = user_info.get('UserId', 'Unknown')
            business_unit_id = user_info.get('BusinessUnitId', 'Unknown')
            
            success_msg = f"✔ D365 connection successful! User ID: {user_id}, Business Unit: {business_unit_id}"
            logger.success(success_msg)
            
            # Test a simple entity query
            entities_url = f"{url}/api/data/{api_version}/accounts?$top=1&$select=accountid,name"
            entities_response = requests.get(entities_url, headers=headers, timeout=30)
            
            if entities_response.status_code == 200:
                accounts_data = entities_response.json()
                account_count = len(accounts_data.get('value', []))
                logger.info(f"Successfully queried accounts table - found {account_count} records in sample")
            else:
                logger.warning(f"Could not query accounts table: {entities_response.status_code}")
            
            return True, success_msg
            
        else:
            error_msg = f"✘ D365 API request failed: {response.status_code} - {response.text}"
            logger.error(error_msg)
            return False, error_msg
            
    except Exception as e:
        error_msg = f"✘ D365 connection failed: {str(e)}"
        logger.error(error_msg)
        return False, error_msg


def test_all_connectivity() -> Dict[str, Tuple[bool, str]]:
    """Test connectivity to all configured services"""
    results = {}
    
    logger.info("🔍 Starting connectivity tests...")
    
    # Test Neo4j
    logger.info("\n" + "="*50)
    logger.info("Testing Neo4j Connectivity")
    logger.info("="*50)
    results['neo4j'] = test_neo4j_connectivity()
    
    # Test D365
    logger.info("\n" + "="*50)
    logger.info("Testing D365 Connectivity")
    logger.info("="*50)
    results['d365'] = test_d365_connectivity()
    
    # Summary
    logger.info("\n" + "="*50)
    logger.info("Connectivity Test Summary")
    logger.info("="*50)
    
    all_passed = True
    for service, (success, message) in results.items():
        status = "✔ PASS" if success else "✘ FAIL"
        logger.info(f"{service.upper()}: {status}")
        if not success:
            all_passed = False
            logger.error(f"  Error: {message}")
    
    if all_passed:
        logger.success("\n✔ All connectivity tests passed!")
    else:
        logger.error("\n⚠ Some connectivity tests failed. Please check the logs above.")
    
    return results