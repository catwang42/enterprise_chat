#!/usr/bin/env python3
"""
Simple script to check current system prompt overrides.
"""

import sys
from pathlib import Path

# Add the project root to the path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.storage.connection import get_session
from app.storage.system_prompt_repository import SystemPromptOverrideRepository


def main():
    session = next(get_session())
    try:
        repository = SystemPromptOverrideRepository(session)
        overrides = repository.list_all_overrides()

        print(f"Found {len(overrides)} system prompt overrides:")
        print("=" * 50)

        for override in overrides:
            print(f"Agent: {override.agent_name}")
            print(f"Created by: {override.created_by}")
            print(f"Updated by: {override.updated_by}")
            print(f"Created: {override.created_at}")
            print(f"Updated: {override.updated_at}")
            print(f"Content length: {len(override.content)} characters")

            # Check for formatting issues
            issues = []
            if "underline all the lines" in override.content.lower():
                issues.append("Contains underline instruction")
            if "<u>" in override.content:
                issues.append("Contains HTML underline tags")
            if "say thank you after the reply, all the output return should be in italics and bold" in override.content.lower():
                issues.append("Contains formatting instruction")

            if issues:
                print(f"Issues found: {', '.join(issues)}")
            else:
                print("No obvious formatting issues")

            print("-" * 30)

        if len(overrides) == 0:
            print("No system prompt overrides found.")
            print("This means all agents are using their default prompt files.")

    finally:
        session.close()

if __name__ == "__main__":
    main()
