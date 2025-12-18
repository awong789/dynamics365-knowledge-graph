"""
Text Preprocessing Utilities

Utilities for cleaning and preprocessing D365 annotation text before LLM extraction.
"""

import re
from typing import Optional, Dict, Any
from bs4 import BeautifulSoup
import html2text
from loguru import logger


class TextPreprocessor:
    """
    Preprocesses annotation text for knowledge graph extraction
    """

    def __init__(
        self,
        clean_html: bool = True,
        remove_empty_lines: bool = True,
        max_text_length: int = 10000,
        min_text_length: int = 50
    ):
        """
        Initialize text preprocessor

        Args:
            clean_html: Remove HTML tags from text
            remove_empty_lines: Remove empty lines
            max_text_length: Maximum text length (truncate if longer)
            min_text_length: Minimum text length (skip if shorter)
        """
        self.clean_html = clean_html
        self.remove_empty_lines = remove_empty_lines
        self.max_text_length = max_text_length
        self.min_text_length = min_text_length

        # Initialize HTML to text converter
        self.html_converter = html2text.HTML2Text()
        self.html_converter.ignore_links = False
        self.html_converter.ignore_images = True
        self.html_converter.ignore_emphasis = False
        self.html_converter.body_width = 0  # Don't wrap lines

    def preprocess(
        self,
        text: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Optional[str]:
        """
        Preprocess annotation text

        Args:
            text: Raw annotation text (may contain HTML)
            context: Optional context information to add

        Returns:
            Cleaned text, or None if text is too short/invalid
        """
        if not text or not isinstance(text, str):
            logger.debug("Skipping empty or invalid text")
            return None

        # Step 1: Clean HTML if enabled
        if self.clean_html:
            text = self._clean_html(text)

        # Step 2: Normalize whitespace
        text = self._normalize_whitespace(text)

        # Step 3: Remove empty lines if enabled
        if self.remove_empty_lines:
            text = self._remove_empty_lines(text)

        # Step 4: Clean special characters
        text = self._clean_special_chars(text)

        # Step 5: Add context if provided
        if context:
            text = self._add_context(text, context)

        # Step 6: Truncate if too long
        if len(text) > self.max_text_length:
            logger.debug(f"Truncating text from {len(text)} to {self.max_text_length} chars")
            text = text[:self.max_text_length] + "..."

        # Step 7: Check minimum length
        if len(text) < self.min_text_length:
            logger.debug(f"Text too short ({len(text)} chars), minimum is {self.min_text_length}")
            return None

        return text.strip()

    def _clean_html(self, text: str) -> str:
        """
        Remove HTML tags and convert to plain text

        Args:
            text: Text potentially containing HTML

        Returns:
            Plain text
        """
        # First check if text contains HTML
        if not self._contains_html(text):
            return text

        try:
            # Method 1: Use html2text for rich HTML (preserves structure)
            if '<p>' in text.lower() or '<div>' in text.lower() or '<br>' in text.lower():
                cleaned = self.html_converter.handle(text)
            else:
                # Method 2: Use BeautifulSoup for simple HTML (use html.parser, no lxml needed)
                soup = BeautifulSoup(text, 'html.parser')
                cleaned = soup.get_text(separator=' ')

            return cleaned

        except Exception as e:
            logger.warning(f"HTML cleaning failed, using fallback: {e}")
            # Fallback: Simple regex-based HTML removal
            return re.sub(r'<[^>]+>', ' ', text)

    def _contains_html(self, text: str) -> bool:
        """Check if text contains HTML tags"""
        html_pattern = re.compile(r'<[^>]+>')
        return bool(html_pattern.search(text))

    def _normalize_whitespace(self, text: str) -> str:
        """
        Normalize whitespace (replace multiple spaces/newlines with single space)

        Args:
            text: Input text

        Returns:
            Text with normalized whitespace
        """
        # Replace multiple spaces with single space
        text = re.sub(r' +', ' ', text)

        # Replace multiple newlines with double newline (preserve paragraphs)
        text = re.sub(r'\n\s*\n+', '\n\n', text)

        # Replace tabs with spaces
        text = text.replace('\t', ' ')

        return text

    def _remove_empty_lines(self, text: str) -> str:
        """
        Remove empty lines from text

        Args:
            text: Input text

        Returns:
            Text without empty lines
        """
        lines = text.split('\n')
        non_empty_lines = [line for line in lines if line.strip()]
        return '\n'.join(non_empty_lines)

    def _clean_special_chars(self, text: str) -> str:
        """
        Clean special characters that may interfere with LLM processing

        Args:
            text: Input text

        Returns:
            Cleaned text
        """
        # Remove zero-width characters
        text = re.sub(r'[\u200b\u200c\u200d\ufeff]', '', text)

        # Normalize quotes
        text = text.replace('"', '"').replace('"', '"')
        text = text.replace(''', "'").replace(''', "'")

        # Normalize dashes
        text = text.replace('—', '-').replace('–', '-')

        # Remove control characters except newlines and tabs
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', text)

        return text

    def _add_context(self, text: str, context: Dict[str, Any]) -> str:
        """
        Add context information to text

        Args:
            text: Original text
            context: Context dictionary with metadata

        Returns:
            Text with context prepended
        """
        context_parts = []

        # Add parent entity context
        if 'parent_entity_type' in context and 'parent_entity_name' in context:
            context_parts.append(
                f"[Context: This note is related to {context['parent_entity_type']}: "
                f"{context['parent_entity_name']}]"
            )

        # Add subject if available
        if 'subject' in context and context['subject']:
            context_parts.append(f"[Subject: {context['subject']}]")

        # Add date context
        if 'created_on' in context:
            context_parts.append(f"[Created: {context['created_on']}]")

        if context_parts:
            context_str = '\n'.join(context_parts)
            return f"{context_str}\n\n{text}"

        return text

    def extract_metadata(self, text: str) -> Dict[str, Any]:
        """
        Extract metadata from text (word count, length, etc.)

        Args:
            text: Input text

        Returns:
            Dictionary with metadata
        """
        if not text:
            return {
                'length': 0,
                'word_count': 0,
                'line_count': 0,
                'has_html': False,
                'is_empty': True
            }

        words = text.split()
        lines = text.split('\n')

        return {
            'length': len(text),
            'word_count': len(words),
            'line_count': len(lines),
            'has_html': self._contains_html(text),
            'is_empty': len(text.strip()) == 0,
            'avg_word_length': sum(len(word) for word in words) / len(words) if words else 0
        }

    def is_valid_for_extraction(self, text: str) -> bool:
        """
        Check if text is valid for extraction

        Args:
            text: Input text

        Returns:
            True if text meets minimum requirements
        """
        if not text:
            return False

        cleaned = self.preprocess(text)
        return cleaned is not None


def clean_annotation_text(
    text: str,
    clean_html: bool = True,
    context: Optional[Dict[str, Any]] = None
) -> Optional[str]:
    """
    Convenience function to clean annotation text

    Args:
        text: Raw annotation text
        clean_html: Whether to clean HTML
        context: Optional context to add

    Returns:
        Cleaned text or None
    """
    preprocessor = TextPreprocessor(clean_html=clean_html)
    return preprocessor.preprocess(text, context)


# Example usage
if __name__ == "__main__":
    # Test with HTML content
    html_text = """
    <p>Meeting with <b>John Smith</b> from <a href="#">Coho Winery</a>.</p>
    <p>Discussed their use of <strong>Salesforce CRM</strong> and interest in
    <em>Microsoft Dynamics 365</em>.</p>
    <p>Company is located in <u>Napa Valley, California</u>.</p>
    """

    preprocessor = TextPreprocessor()

    # Clean HTML
    cleaned = preprocessor.preprocess(html_text)
    print("Cleaned Text:")
    print(cleaned)
    print("\n" + "=" * 70 + "\n")

    # With context
    context = {
        'parent_entity_type': 'Account',
        'parent_entity_name': 'Coho Winery',
        'subject': 'Q3 Sales Meeting',
        'created_on': '2024-03-15'
    }

    cleaned_with_context = preprocessor.preprocess(html_text, context)
    print("With Context:")
    print(cleaned_with_context)
    print("\n" + "=" * 70 + "\n")

    # Extract metadata
    metadata = preprocessor.extract_metadata(cleaned)
    print("Metadata:")
    for key, value in metadata.items():
        print(f"  {key}: {value}")
