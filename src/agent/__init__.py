"""
Del-MaintOps Copilot - Agentic AI, RAG & MCP Orchestration (Milestone 4)
------------------------------------------------------------------------
Paket ini berisi komponen orkestrasi agen cerdas Milestone 4:
- ``database``: Basis data operasional SQLite persisten (tiket, teknisi, gudang IT, log).
- ``mcp_server``: Server alat bisnis modular berbasis standar FastMCP.
- ``agent_core``: Modul ReAct Agent (Thought-Action-Observation) berbasis Google Gemini 2.5 Flash,
  ChromaDB RAG, dan MCP Tool Calling dengan mitigasi halusinasi dan koreksi diri.
"""

from __future__ import annotations
