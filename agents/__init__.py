"""AI agent factory — returns the right agent for each tool."""

_agents = {}


def get_agent(tool_id: str):
    """Return a singleton agent instance for the given tool."""
    if tool_id in _agents:
        return _agents[tool_id]

    if tool_id == 'sizing':
        from agents.sizing_agent import SizingAgent
        _agents[tool_id] = SizingAgent()
    elif tool_id == 'advisor':
        from agents.advisor_agent import AdvisorAgent
        _agents[tool_id] = AdvisorAgent()
    elif tool_id == 'compare':
        from agents.comparison_agent import ComparisonAgent
        _agents[tool_id] = ComparisonAgent()
    elif tool_id == 'report':
        from agents.report_agent import ReportAgent
        _agents[tool_id] = ReportAgent()
    else:
        raise ValueError(f"Unknown agent tool: {tool_id}")

    return _agents[tool_id]
