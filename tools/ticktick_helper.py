"""
TickTick Helper - sprawdzanie statusu zadań przez MCP
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional


class TickTickHelper:
    """
    Helper do sprawdzania statusu zadań w TickTick przez MCP

    Note: Integracja z MCP odbywa się przez Claude SDK
    Ten helper tylko formatuje dane dla Claude
    """

    def __init__(self):
        pass

    def format_tasks_context(
        self,
        tasks_data: Optional[Dict] = None
    ) -> str:
        """
        Formatuje dane z TickTick dla Claude jako kontekst

        Args:
            tasks_data: Dane zadań z TickTick MCP (opcjonalne)
                Format: {
                    "completed_yesterday": [...],
                    "pending_yesterday": [...],
                    "older_pending": [...]
                }

        Returns:
            Sformatowany tekst dla Claude
        """

        if not tasks_data:
            return self._generate_placeholder_context()

        lines = []
        lines.append("# TICKTICK STATUS")
        lines.append("")

        # Wczorajsze zadania ukończone
        completed_yesterday = tasks_data.get("completed_yesterday", [])
        if completed_yesterday:
            lines.append("## Wczoraj - Ukończone ✅")
            for task in completed_yesterday:
                title = task.get("title", "Untitled")
                created = task.get("created", "")
                lines.append(f"- ✅ {title} (dodane: {created})")
            lines.append("")

        # Wczorajsze zadania pending
        pending_yesterday = tasks_data.get("pending_yesterday", [])
        if pending_yesterday:
            lines.append("## Wczoraj - Nieukończone ⏳")
            for task in pending_yesterday:
                title = task.get("title", "Untitled")
                created = task.get("created", "")
                lines.append(f"- ⏳ {title} (dodane: {created})")
            lines.append("")

        # Starsze zadania pending
        older_pending = tasks_data.get("older_pending", [])
        if older_pending:
            lines.append("## Starsze zadania - Pending ⏳")
            for task in older_pending:
                title = task.get("title", "Untitled")
                created = task.get("created", "")
                days_ago = self._calculate_days_ago(created)
                lines.append(f"- ⏳ {title} (rozpoczęte: {created}, {days_ago} dni temu)")
            lines.append("")

        if not (completed_yesterday or pending_yesterday or older_pending):
            return "(Brak zadań w TickTick)"

        return "\n".join(lines)

    def _generate_placeholder_context(self) -> str:
        """
        Generuje placeholder context gdy brak danych z TickTick
        (np. gdy MCP nie działa)
        """
        return """# TICKTICK STATUS

(TickTick MCP niedostępne - agent może zapytać użytkownika o status zadań)
"""

    def _calculate_days_ago(self, date_str: str) -> int:
        """
        Oblicza ile dni temu była data

        Args:
            date_str: Data w formacie ISO 8601

        Returns:
            Liczba dni temu
        """
        try:
            task_date = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            now = datetime.now(task_date.tzinfo)
            delta = now - task_date
            return delta.days
        except (ValueError, AttributeError):
            return 0

    @staticmethod
    def parse_ticktick_mcp_response(mcp_data: List[Dict]) -> Dict:
        """
        Parsuje surową odpowiedź z TickTick MCP do struktury dla format_tasks_context

        Args:
            mcp_data: Lista zadań z TickTick MCP

        Returns:
            Sparsowane dane: {
                "completed_yesterday": [...],
                "pending_yesterday": [...],
                "older_pending": [...]
            }
        """
        today = datetime.now().date()
        yesterday = today - timedelta(days=1)

        completed_yesterday = []
        pending_yesterday = []
        older_pending = []

        for task in mcp_data:
            # Parse daty
            created_str = task.get("createdTime", "")
            completed_str = task.get("completedTime", "")
            status = task.get("status", 0)  # 0=pending, 2=completed

            try:
                created_date = datetime.fromisoformat(
                    created_str.replace("Z", "+00:00")
                ).date()
            except (ValueError, AttributeError):
                continue

            # Ukończone wczoraj
            if status == 2 and completed_str:
                try:
                    completed_date = datetime.fromisoformat(
                        completed_str.replace("Z", "+00:00")
                    ).date()

                    if completed_date == yesterday:
                        completed_yesterday.append(task)
                except (ValueError, AttributeError):
                    pass

            # Pending wczoraj (utworzone wczoraj, nieukończone)
            elif status == 0 and created_date == yesterday:
                pending_yesterday.append(task)

            # Starsze pending (utworzone wcześniej, nieukończone)
            elif status == 0 and created_date < yesterday:
                older_pending.append(task)

        return {
            "completed_yesterday": completed_yesterday,
            "pending_yesterday": pending_yesterday,
            "older_pending": older_pending
        }
