"""
Tests for Multi-User Agent Manager
"""

from unittest.mock import AsyncMock, Mock, patch

import pytest

from src.agent.multi_user_manager import MultiUserAgentManager


@pytest.fixture
def manager():
    """Create MultiUserAgentManager instance"""
    with patch("src.agent.multi_user_manager.get_ai_brain"):
        return MultiUserAgentManager()


@pytest.mark.asyncio
async def test_register_user(manager, sample_user_address):
    """Test registering a new user"""
    result = await manager.register_user(sample_user_address, enabled=True)

    assert result["status"] == "success"
    assert result["user_address"] == sample_user_address
    assert sample_user_address in manager.user_agents
    assert manager.user_agents[sample_user_address].enabled is True


@pytest.mark.asyncio
async def test_register_user_already_registered(manager, sample_user_address):
    """Test registering an already registered user"""
    await manager.register_user(sample_user_address)
    result = await manager.register_user(sample_user_address)

    assert result["status"] == "already_registered"


@pytest.mark.asyncio
async def test_update_user_config(manager, sample_user_address):
    """Test updating user configuration"""
    await manager.register_user(sample_user_address, enabled=True)

    result = await manager.update_user_config(sample_user_address, enabled=False)

    assert result["status"] == "success"
    assert manager.user_agents[sample_user_address].enabled is False


@pytest.mark.asyncio
async def test_update_user_config_not_registered(manager, sample_user_address):
    """Test updating config for unregistered user"""
    result = await manager.update_user_config(sample_user_address, enabled=False)

    assert result["status"] == "error"
    assert "not registered" in result["message"].lower()


@pytest.mark.asyncio
async def test_start_user_agent(manager, sample_user_address):
    """Test starting an agent for a user"""
    await manager.register_user(sample_user_address, enabled=True)

    with patch.object(manager, "_run_user_agent_loop", new_callable=AsyncMock):
        result = await manager.start_user_agent(sample_user_address)

    assert result["status"] == "started"
    assert manager.user_agents[sample_user_address].running is True


@pytest.mark.asyncio
async def test_start_user_agent_already_running(manager, sample_user_address):
    """Test starting an agent that's already running"""
    await manager.register_user(sample_user_address, enabled=True)

    with patch.object(manager, "_run_user_agent_loop", new_callable=AsyncMock):
        await manager.start_user_agent(sample_user_address)
        result = await manager.start_user_agent(sample_user_address)

    assert result["status"] == "already_running"


@pytest.mark.asyncio
async def test_start_user_agent_disabled(manager, sample_user_address):
    """Test starting an agent for a disabled user"""
    await manager.register_user(sample_user_address, enabled=False)

    result = await manager.start_user_agent(sample_user_address)

    assert result["status"] == "disabled"


@pytest.mark.asyncio
async def test_stop_user_agent(manager, sample_user_address):
    """Test stopping a running agent"""
    await manager.register_user(sample_user_address, enabled=True)

    with patch.object(manager, "_run_user_agent_loop", new_callable=AsyncMock):
        await manager.start_user_agent(sample_user_address)

    result = await manager.stop_user_agent(sample_user_address)

    assert result["status"] == "stopped"
    assert manager.user_agents[sample_user_address].running is False


@pytest.mark.asyncio
async def test_stop_user_agent_not_running(manager, sample_user_address):
    """Test stopping an agent that's not running"""
    await manager.register_user(sample_user_address)

    result = await manager.stop_user_agent(sample_user_address)

    assert result["status"] == "not_running"


@pytest.mark.asyncio
async def test_get_user_status(manager, sample_user_address):
    """Test getting user status"""
    await manager.register_user(sample_user_address, enabled=True)

    status = await manager.get_user_status(sample_user_address)

    assert status["user_address"] == sample_user_address
    assert status["enabled"] is True
    assert status["running"] is False
    assert status["iteration_count"] == 0


@pytest.mark.asyncio
async def test_get_user_status_not_registered(manager, sample_user_address):
    """Test getting status for unregistered user"""
    status = await manager.get_user_status(sample_user_address)

    assert status["status"] == "error"


@pytest.mark.asyncio
async def test_get_all_users_status(manager, sample_user_address, sample_user_address_2):
    """Test getting status for all users"""
    await manager.register_user(sample_user_address, enabled=True)
    await manager.register_user(sample_user_address_2, enabled=False)

    all_status = await manager.get_all_users_status()

    assert all_status["total_users"] == 2
    assert all_status["active_agents"] == 0
    assert sample_user_address in all_status["users"]
    assert sample_user_address_2 in all_status["users"]


@pytest.mark.asyncio
async def test_execute_once_for_user(manager, sample_user_address, mock_sensor_data):
    """Test executing one agent cycle for a user"""
    await manager.register_user(sample_user_address)

    with (
        patch("src.agent.multi_user_manager.sense_environment") as mock_sense,
        patch.object(manager.brain, "think") as mock_think,
        patch("src.agent.multi_user_manager.ActionExecutor") as mock_executor_class,
    ):
        # Setup mocks
        mock_sense_data = Mock()
        mock_sense_data.to_dict.return_value = mock_sensor_data
        mock_sense.return_value = mock_sense_data

        mock_decision = Mock()
        mock_decision.reasoning = "Test reasoning"
        mock_decision.actions = []
        mock_think.return_value = mock_decision

        mock_executor = Mock()
        mock_executor.execute_decision.return_value = True
        mock_executor_class.return_value = mock_executor

        # Execute
        result = await manager.execute_once_for_user(sample_user_address)

    assert result["status"] == "success"
    assert result["user_address"] == sample_user_address
    assert "sensor_data" in result
    assert "decision" in result


@pytest.mark.asyncio
async def test_execute_once_for_user_not_registered(manager, sample_user_address):
    """Test executing for unregistered user"""
    result = await manager.execute_once_for_user(sample_user_address)

    assert result["status"] == "error"


@pytest.mark.asyncio
async def test_stop_all_agents(manager, sample_user_address, sample_user_address_2):
    """Test stopping all running agents"""
    await manager.register_user(sample_user_address, enabled=True)
    await manager.register_user(sample_user_address_2, enabled=True)

    with patch.object(manager, "_run_user_agent_loop", new_callable=AsyncMock):
        await manager.start_user_agent(sample_user_address)
        await manager.start_user_agent(sample_user_address_2)

    await manager.stop_all_agents()

    assert manager.user_agents[sample_user_address].running is False
    assert manager.user_agents[sample_user_address_2].running is False
