"""
D365 Data Extractors Module

This module contains classes for extracting data from Microsoft Dynamics 365.
"""

from .client import D365Client
from .base import BaseExtractor
from .account import AccountExtractor
from .contact import ContactExtractor
from .lead import LeadExtractor
from .opportunity import OpportunityExtractor
from .order import OrderExtractor, InvoiceExtractor
from .activity import EmailExtractor, PhoneCallExtractor, AppointmentExtractor
from .activityparty import ActivityPartyExtractor
from .note import NoteExtractor

__all__ = [
    'D365Client',
    'BaseExtractor',
    'AccountExtractor',
    'ContactExtractor',
    'LeadExtractor',
    'OpportunityExtractor',
    'OrderExtractor',
    'InvoiceExtractor',
    'EmailExtractor',
    'PhoneCallExtractor',
    'AppointmentExtractor',
    'ActivityPartyExtractor',
    'NoteExtractor'
]
