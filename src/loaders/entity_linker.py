"""
Entity Linker for Annotation KG

Links extracted entities (Person, Company, Deal) to existing D365 entities
(Contact, Account, Opportunity) using fuzzy matching.
"""

from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from loguru import logger

# Fuzzy matching
try:
    from fuzzywuzzy import fuzz
    from fuzzywuzzy import process
    HAS_FUZZYWUZZY = True
except ImportError:
    HAS_FUZZYWUZZY = False
    logger.warning("fuzzywuzzy not installed. Install with: pip install fuzzywuzzy python-Levenshtein")


@dataclass
class EntityMatch:
    """Represents a match between extracted entity and D365 entity"""
    extracted_entity_id: str
    extracted_entity_name: str
    extracted_entity_type: str

    d365_entity_id: str
    d365_entity_name: str
    d365_entity_type: str

    confidence_score: float
    match_algorithm: str
    matched_field: str


class EntityLinker:
    """
    Links extracted entities to D365 entities using fuzzy matching
    """

    def __init__(self, confidence_threshold: float = 0.85):
        """
        Initialize entity linker

        Args:
            confidence_threshold: Minimum confidence score for a match (0.0-1.0)
        """
        if not HAS_FUZZYWUZZY:
            raise ImportError(
                "fuzzywuzzy is required for entity linking. "
                "Install with: pip install fuzzywuzzy python-Levenshtein"
            )

        self.confidence_threshold = confidence_threshold

        # Match algorithm confidence thresholds
        self.algorithm_thresholds = {
            'exact_match': 1.0,
            'normalized_match': 0.95,
            'fuzzy_match': 0.85,
            'token_set_match': 0.80
        }

    def link_person_to_contact(
        self,
        person_entities: List[Dict[str, Any]],
        contacts: List[Dict[str, Any]]
    ) -> List[EntityMatch]:
        """
        Link extracted Person entities to D365 Contact entities

        Args:
            person_entities: List of extracted Person entities with 'id', 'name', 'properties'
            contacts: List of D365 Contact entities with 'contactid', 'fullname', 'emailaddress1'

        Returns:
            List of EntityMatch objects
        """
        logger.info(f"Linking {len(person_entities)} Person entities to {len(contacts)} Contacts...")

        matches = []

        for person in person_entities:
            person_name = person.get('name', '')
            person_email = person.get('properties', {}).get('email', '')

            best_match = None
            best_score = 0.0
            best_algorithm = None
            best_field = None

            for contact in contacts:
                contact_name = contact.get('fullname', '')
                contact_email = contact.get('emailaddress1', '')

                # Try matching on name
                name_score, name_algorithm = self._match_string(person_name, contact_name)

                if name_score > best_score:
                    best_score = name_score
                    best_match = contact
                    best_algorithm = name_algorithm
                    best_field = 'fullname'

                # Try matching on email (if available)
                if person_email and contact_email:
                    email_score, email_algorithm = self._match_string(person_email, contact_email)

                    if email_score > best_score:
                        best_score = email_score
                        best_match = contact
                        best_algorithm = email_algorithm
                        best_field = 'emailaddress1'

            # Create match if confidence threshold met
            if best_match and best_score >= self.confidence_threshold:
                match = EntityMatch(
                    extracted_entity_id=person['id'],
                    extracted_entity_name=person_name,
                    extracted_entity_type='Person',
                    d365_entity_id=best_match.get('contactid', ''),
                    d365_entity_name=best_match.get('fullname', ''),
                    d365_entity_type='Contact',
                    confidence_score=best_score,
                    match_algorithm=best_algorithm,
                    matched_field=best_field
                )
                matches.append(match)

                logger.debug(
                    f"Matched Person '{person_name}' to Contact '{best_match.get('fullname')}' "
                    f"(confidence: {best_score:.2f}, algorithm: {best_algorithm})"
                )

        logger.info(f"Found {len(matches)} Person-Contact matches")
        return matches

    def link_company_to_account(
        self,
        company_entities: List[Dict[str, Any]],
        accounts: List[Dict[str, Any]]
    ) -> List[EntityMatch]:
        """
        Link extracted Company entities to D365 Account entities

        Args:
            company_entities: List of extracted Company entities
            accounts: List of D365 Account entities

        Returns:
            List of EntityMatch objects
        """
        logger.info(f"Linking {len(company_entities)} Company entities to {len(accounts)} Accounts...")

        matches = []

        for company in company_entities:
            company_name = company.get('name', '')

            best_match = None
            best_score = 0.0
            best_algorithm = None

            for account in accounts:
                account_name = account.get('name', '')

                # Match on name
                score, algorithm = self._match_string(company_name, account_name)

                if score > best_score:
                    best_score = score
                    best_match = account
                    best_algorithm = algorithm

            # Create match if confidence threshold met
            if best_match and best_score >= self.confidence_threshold:
                match = EntityMatch(
                    extracted_entity_id=company['id'],
                    extracted_entity_name=company_name,
                    extracted_entity_type='Company',
                    d365_entity_id=best_match.get('accountid', ''),
                    d365_entity_name=best_match.get('name', ''),
                    d365_entity_type='Account',
                    confidence_score=best_score,
                    match_algorithm=best_algorithm,
                    matched_field='name'
                )
                matches.append(match)

                logger.debug(
                    f"Matched Company '{company_name}' to Account '{best_match.get('name')}' "
                    f"(confidence: {best_score:.2f}, algorithm: {best_algorithm})"
                )

        logger.info(f"Found {len(matches)} Company-Account matches")
        return matches

    def link_deal_to_opportunity(
        self,
        deal_entities: List[Dict[str, Any]],
        opportunities: List[Dict[str, Any]]
    ) -> List[EntityMatch]:
        """
        Link extracted Deal entities to D365 Opportunity entities

        Args:
            deal_entities: List of extracted Deal entities
            opportunities: List of D365 Opportunity entities

        Returns:
            List of EntityMatch objects
        """
        logger.info(f"Linking {len(deal_entities)} Deal entities to {len(opportunities)} Opportunities...")

        matches = []

        for deal in deal_entities:
            deal_name = deal.get('name', '')
            deal_value = deal.get('properties', {}).get('value')

            best_match = None
            best_score = 0.0
            best_algorithm = None
            best_field = None

            for opp in opportunities:
                opp_name = opp.get('name', '')
                opp_value = opp.get('estimatedvalue')

                # Match on name
                name_score, name_algorithm = self._match_string(deal_name, opp_name)

                if name_score > best_score:
                    best_score = name_score
                    best_match = opp
                    best_algorithm = name_algorithm
                    best_field = 'name'

                # Boost score if value matches (within 10% tolerance)
                if deal_value and opp_value:
                    try:
                        deal_val = float(deal_value)
                        opp_val = float(opp_value)

                        if abs(deal_val - opp_val) / max(deal_val, opp_val) < 0.1:
                            # Value matches, increase confidence
                            name_score = min(name_score + 0.1, 1.0)

                            if name_score > best_score:
                                best_score = name_score
                                best_match = opp
                                best_algorithm = f"{name_algorithm} + value_match"
                                best_field = 'name + estimatedvalue'

                    except (ValueError, TypeError):
                        pass

            # Create match if confidence threshold met
            if best_match and best_score >= self.confidence_threshold:
                match = EntityMatch(
                    extracted_entity_id=deal['id'],
                    extracted_entity_name=deal_name,
                    extracted_entity_type='Deal',
                    d365_entity_id=best_match.get('opportunityid', ''),
                    d365_entity_name=best_match.get('name', ''),
                    d365_entity_type='Opportunity',
                    confidence_score=best_score,
                    match_algorithm=best_algorithm,
                    matched_field=best_field
                )
                matches.append(match)

                logger.debug(
                    f"Matched Deal '{deal_name}' to Opportunity '{best_match.get('name')}' "
                    f"(confidence: {best_score:.2f}, algorithm: {best_algorithm})"
                )

        logger.info(f"Found {len(matches)} Deal-Opportunity matches")
        return matches

    def _match_string(self, str1: str, str2: str) -> Tuple[float, str]:
        """
        Match two strings using multiple algorithms

        Args:
            str1: First string
            str2: Second string

        Returns:
            Tuple of (confidence_score, algorithm_name)
        """
        if not str1 or not str2:
            return 0.0, 'no_data'

        # Algorithm 1: Exact match
        if str1 == str2:
            return 1.0, 'exact_match'

        # Algorithm 2: Normalized match (case-insensitive, whitespace-normalized)
        norm1 = self._normalize_string(str1)
        norm2 = self._normalize_string(str2)

        if norm1 == norm2:
            return 0.95, 'normalized_match'

        # Algorithm 3: Fuzzy match (Levenshtein distance)
        fuzzy_score = fuzz.ratio(norm1, norm2) / 100.0

        if fuzzy_score >= self.algorithm_thresholds['fuzzy_match']:
            return fuzzy_score, 'fuzzy_match'

        # Algorithm 4: Token set match (handles reordering, partial matches)
        token_set_score = fuzz.token_set_ratio(norm1, norm2) / 100.0

        if token_set_score >= self.algorithm_thresholds['token_set_match']:
            return token_set_score, 'token_set_match'

        # No good match found
        return max(fuzzy_score, token_set_score), 'low_confidence'

    def _normalize_string(self, s: str) -> str:
        """
        Normalize string for matching (lowercase, trim, collapse whitespace)

        Args:
            s: Input string

        Returns:
            Normalized string
        """
        import re

        # Lowercase
        s = s.lower()

        # Remove special characters (keep alphanumeric and spaces)
        s = re.sub(r'[^a-z0-9\s]', ' ', s)

        # Collapse multiple spaces
        s = re.sub(r'\s+', ' ', s)

        # Trim
        s = s.strip()

        return s

    def create_linking_relationships(
        self,
        matches: List[EntityMatch]
    ) -> List[Dict[str, Any]]:
        """
        Create relationship records from entity matches

        Args:
            matches: List of EntityMatch objects

        Returns:
            List of relationship dictionaries for Neo4j loading
        """
        relationships = []

        for match in matches:
            # Determine relationship type based on entity types
            if match.extracted_entity_type == 'Person' and match.d365_entity_type == 'Contact':
                rel_type = 'SAME_AS'
            elif match.extracted_entity_type == 'Company' and match.d365_entity_type == 'Account':
                rel_type = 'SAME_AS'
            elif match.extracted_entity_type == 'Deal' and match.d365_entity_type == 'Opportunity':
                rel_type = 'MENTIONED_IN_NOTE'
            else:
                rel_type = 'LINKED_TO'

            relationship = {
                'from_id': match.extracted_entity_id,
                'from_type': f"Extracted{match.extracted_entity_type}",
                'to_id': match.d365_entity_id,
                'to_type': match.d365_entity_type,
                'relationship_type': rel_type,
                'properties': {
                    'confidence_score': match.confidence_score,
                    'match_algorithm': match.match_algorithm,
                    'matched_field': match.matched_field,
                    'extracted_entity_name': match.extracted_entity_name,
                    'd365_entity_name': match.d365_entity_name
                }
            }

            relationships.append(relationship)

        return relationships


# Example usage
if __name__ == "__main__":
    # Sample data
    person_entities = [
        {
            'id': 'person-1',
            'name': 'John Smith',
            'properties': {'email': 'john.smith@example.com'}
        },
        {
            'id': 'person-2',
            'name': 'Sarah Johnson',
            'properties': {}
        }
    ]

    contacts = [
        {
            'contactid': 'contact-1',
            'fullname': 'John R. Smith',
            'emailaddress1': 'john.smith@example.com'
        },
        {
            'contactid': 'contact-2',
            'fullname': 'Sarah M. Johnson',
            'emailaddress1': 'sarah.j@company.com'
        }
    ]

    # Link entities
    linker = EntityLinker(confidence_threshold=0.85)
    matches = linker.link_person_to_contact(person_entities, contacts)

    print(f"\nFound {len(matches)} matches:")
    for match in matches:
        print(f"  {match.extracted_entity_name} -> {match.d365_entity_name}")
        print(f"    Confidence: {match.confidence_score:.2f}")
        print(f"    Algorithm: {match.match_algorithm}")
        print(f"    Field: {match.matched_field}")

    # Create relationships
    relationships = linker.create_linking_relationships(matches)
    print(f"\nCreated {len(relationships)} linking relationships")
