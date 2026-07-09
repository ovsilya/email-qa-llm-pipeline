"""
Prompt Management Utilities for Email QA System

This module handles loading and formatting prompt templates for LLM detection.
"""

from pathlib import Path
from typing import Union


def load_prompt_template(prompt_file: Union[str, Path], output_dir: Path) -> str:
    """Loads the prompt template from a text file.
    
    Args:
        prompt_file: Path to the prompt template file (can be relative to script directory or absolute)
        output_dir: Base directory for resolving relative paths
    
    Returns:
        str: Contents of the prompt template file
    
    Raises:
        FileNotFoundError: If the prompt file doesn't exist
        IOError: If there's an error reading the file
    """
    # Convert to Path if it's a string
    prompt_path = Path(prompt_file)
    
    # If relative path, resolve relative to script directory
    if not prompt_path.is_absolute():
        prompt_path = output_dir / prompt_path
    
    if not prompt_path.exists():
        raise FileNotFoundError(
            f"Prompt template file not found: {prompt_path}\n"
            f"Please create the file or specify a valid path with --prompt argument"
        )
    
    try:
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as e:
        raise IOError(f"Error reading prompt template file {prompt_path}: {e}")


def create_detection_prompt(
    eml_content: str,
    subject: str,
    to_email: str,
    prompt_file: Union[str, Path],
    output_dir: Path,
) -> str:
    """Builds the LLM prompt for detecting email issues from raw .eml file content.
    
    The LLM receives the entire raw .eml file content and must parse it to extract
    headers, HTML content, find links, decode URLs, and detect issues without preprocessing.
    
    Args:
        eml_content: Raw .eml file content as string (decoded from bytes)
        subject: Email subject line (for metadata display)
        to_email: Recipient email address (for metadata display)
        prompt_file: Path to the prompt template file
        output_dir: Base directory for resolving relative paths
    
    Returns:
        str: Complete prompt as a single user message
    """
    # Load prompt template from file
    template = load_prompt_template(prompt_file, output_dir)
    
    # Remove <system> tags if present (for backward compatibility)
    if "<system>" in template and "</system>" in template:
        system_start = template.find("<system>") + len("<system>")
        system_end = template.find("</system>")
        template = template[system_start:system_end].strip()
    
    # Replace placeholders in the template
    # Note: No truncation - pass entire .eml content to LLM
    prompt = template.format(
        subject=subject,
        to_email=to_email,
        email_content=eml_content
    )

    return prompt

