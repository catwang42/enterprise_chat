"""
Section contract for the Energon report composition system.

Every report section implements ``ReportSection`` and returns a
``SectionOutput`` from its ``render()`` method.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .context import ReportContext


@dataclass
class SectionOutput:
    """Self-contained rendering artefact produced by a section renderer.

    * ``html``  — HTML fragment (no <html>/<body>), ready to be placed inside
                  the report shell's ``<div class="report-content">``.
    * ``css``   — Section-specific *layout* CSS.  Visual tokens come from
                  tokens.css / base.css and must NOT be redeclared here.
    * ``js``    — Optional JavaScript (chart init, DataTables, tabs).
    """

    html: str
    css: str = ""
    js: str = ""


class ReportSection(ABC):
    """Abstract base class that every section renderer must subclass."""

    section_id: str = ""
    display_name: str = ""

    @abstractmethod
    def render(self, context: ReportContext, **params) -> SectionOutput:
        """Produce the HTML/CSS/JS for this section.

        Parameters
        ----------
        context : ReportContext
            Shared data bag with pre-computed metrics, charts, and metadata.
        **params
            Per-section parameters declared in ``DEFAULT_REPORT_LAYOUT``
            (e.g. ``show_leaderboard=True``).
        """
        ...
