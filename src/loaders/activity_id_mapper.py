"""
Activity ID to Type Mapper

Maps activitypointer IDs to specific activity types (email, phonecall, appointment).
D365 ActivityParty records reference activitypointer, but we extract specific activity types.
"""

from typing import Dict, Optional, List, Any
from pathlib import Path
import json
from loguru import logger


class ActivityIdMapper:
    """
    Maps activity IDs from the generic activitypointer type to specific types.

    In D365, all activities (email, phonecall, appointment) inherit from activitypointer.
    ActivityParty records reference activitypointer, but our graph has specific activity nodes.
    This mapper resolves activitypointer IDs to the actual activity type.
    """

    def __init__(self):
        """Initialize the mapper with empty mappings"""
        self.id_to_type: Dict[str, str] = {}  # activity_id -> entity_type
        self.id_to_label: Dict[str, str] = {}  # activity_id -> Neo4j label

        # Map D365 entity types to Neo4j labels
        self.type_to_label = {
            'email': 'Email',
            'phonecall': 'PhoneCall',
            'appointment': 'Appointment'
        }

    def load_mappings_from_files(self, data_directory: Path) -> int:
        """
        Load activity ID mappings from extracted data files.

        Args:
            data_directory: Directory containing extracted activity data

        Returns:
            Number of activity IDs mapped
        """
        activity_types = ['email', 'phonecall', 'appointment']
        mapped_count = 0

        for activity_type in activity_types:
            activity_dir = data_directory / activity_type
            if not activity_dir.exists():
                logger.debug(f"Activity directory not found: {activity_dir}")
                continue

            # Process all JSONL files for this activity type
            for jsonl_file in activity_dir.glob('*.jsonl'):
                try:
                    with open(jsonl_file, 'r', encoding='utf-8') as f:
                        for line in f:
                            record = json.loads(line)

                            # All activities have 'activityid' field
                            activity_id = record.get('activityid')
                            if activity_id:
                                self.id_to_type[activity_id] = activity_type
                                self.id_to_label[activity_id] = self.type_to_label[activity_type]
                                mapped_count += 1

                except Exception as e:
                    logger.warning(f"Error reading {jsonl_file}: {e}")

        logger.info(f"Mapped {mapped_count} activity IDs to specific types")
        logger.debug(f"  Email: {sum(1 for t in self.id_to_type.values() if t == 'email')}")
        logger.debug(f"  PhoneCall: {sum(1 for t in self.id_to_type.values() if t == 'phonecall')}")
        logger.debug(f"  Appointment: {sum(1 for t in self.id_to_type.values() if t == 'appointment')}")

        return mapped_count

    def resolve_activity_type(self, activity_id: str, default_type: str = 'activitypointer') -> str:
        """
        Resolve an activity ID to its specific type.

        Args:
            activity_id: The activity ID to resolve
            default_type: Type to return if ID not found

        Returns:
            Specific activity type (email, phonecall, appointment) or default
        """
        return self.id_to_type.get(activity_id, default_type)

    def resolve_activity_label(self, activity_id: str, default_label: str = 'Activity') -> str:
        """
        Resolve an activity ID to its Neo4j label.

        Args:
            activity_id: The activity ID to resolve
            default_label: Label to return if ID not found

        Returns:
            Neo4j label (Email, PhoneCall, Appointment) or default
        """
        return self.id_to_label.get(activity_id, default_label)

    def get_stats(self) -> Dict[str, int]:
        """Get mapping statistics"""
        return {
            'total_mapped': len(self.id_to_type),
            'email_count': sum(1 for t in self.id_to_type.values() if t == 'email'),
            'phonecall_count': sum(1 for t in self.id_to_type.values() if t == 'phonecall'),
            'appointment_count': sum(1 for t in self.id_to_type.values() if t == 'appointment')
        }
