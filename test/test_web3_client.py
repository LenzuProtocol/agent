"""
Tests for Web3 client
"""

from unittest.mock import Mock, patch

import pytest

from src.blockchain.web3_client import Web3Client


@pytest.fixture
def web3_client(mock_web3, mock_account):
    """Create Web3Client with mocked dependencies"""
    with (
        patch("src.blockchain.web3_client.Web3") as mock_web3_class,
        patch("src.blockchain.web3_client.Account") as mock_account_class,
    ):
        mock_web3_class.return_value = mock_web3
        mock_account_class.from_key.return_value = mock_account

        client = Web3Client()
        return client


def test_web3_client_initialization(web3_client, mock_web3):
    """Test Web3Client initializes correctly"""
    assert web3_client.w3 == mock_web3
    assert web3_client.address == "0x742d35Cc6634C0532925a3b844Bc9e7595f0bEb"
    mock_web3.is_connected.assert_called_once()


def test_web3_client_connection_failure():
    """Test Web3Client raises error on connection failure"""
    with patch("src.blockchain.web3_client.Web3") as mock_web3_class:
        mock_web3 = Mock()
        mock_web3.is_connected.return_value = False
        mock_web3_class.return_value = mock_web3

        with pytest.raises(ConnectionError, match="Failed to connect"):
            Web3Client()


def test_get_balance(web3_client, mock_web3):
    """Test getting native balance"""
    balance = web3_client.get_balance()

    assert balance == 1000000000000000000
    mock_web3.eth.get_balance.assert_called_with(web3_client.address)


def test_get_balance_eth(web3_client):
    """Test getting balance in ETH units"""
    balance_eth = web3_client.get_balance_eth()

    assert balance_eth == 1.0


def test_get_nonce(web3_client, mock_web3):
    """Test getting transaction nonce"""
    nonce = web3_client.get_nonce()

    assert nonce == 1
    mock_web3.eth.get_transaction_count.assert_called_with(web3_client.address)


def test_get_gas_price(web3_client, mock_web3):
    """Test getting current gas price"""
    gas_price = web3_client.get_gas_price()

    assert gas_price == 1000000000


def test_wait_for_transaction_success(web3_client, mock_web3):
    """Test waiting for successful transaction"""
    mock_receipt = Mock()
    mock_receipt.status = 1
    mock_web3.eth.wait_for_transaction_receipt.return_value = mock_receipt

    receipt = web3_client.wait_for_transaction("0xabc123")

    assert receipt.status == 1
    mock_web3.eth.wait_for_transaction_receipt.assert_called_once()


def test_wait_for_transaction_failure(web3_client, mock_web3):
    """Test waiting for failed transaction"""
    mock_receipt = Mock()
    mock_receipt.status = 0
    mock_web3.eth.wait_for_transaction_receipt.return_value = mock_receipt

    receipt = web3_client.wait_for_transaction("0xfailed")

    assert receipt.status == 0
