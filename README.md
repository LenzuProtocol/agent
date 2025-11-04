# Lenzu Agent Service

**Internal service** for autonomous liquidity management operations on Somnia blockchain, featuring multi-user agent management, AI-powered decision making, real-time price oracles, and comprehensive analytics.

**Service URL:** `https://agent.lenzu.fun` (Port 8000)

> **Note:** This is an internal service. Public users should use the Backend API at `https://api.lenzu.fun`

## Architecture

```
Frontend (lenzu.fun)
       ↓
Agent Service (agent.lenzu.fun)
       ↑           
   Price API
   Real-time
   Portfolio
   Analytics 
       ↓
┌──────────────────┐
│  Multi-Services  │
│  ┌─────────────┐ │
│  │ Price       │ │
│  │ Oracle      │ │
│  │ (Hourly)    │ │
│  └─────────────┘ │
│  ┌─────────────┐ │
│  │ Multi-User  │ │
│  │ Agent Mgmt  │ │
│  └─────────────┘ │
│  ┌─────────────┐ │
│  │ Statistics  │ │
│  │ & Analytics │ │
│  └─────────────┘ │
└──────────────────┘
       ↓
┌─────────────────┐
│ SQLite Database │
│ - User Data     │
│ - Price History │
│ - Portfolio     │
│ - Transactions  │
└─────────────────┘
       ↓
Blockchain (Somnia)
```

### Agent Service Structure

```
agent/
├── main.py                     # FastAPI service (port 8000)
├── manage_db.py               # Database management utilities
├── config/
│   └── settings.py             # Configuration
├── src/
│   ├── blockchain/             # Web3 & contracts
│   │   ├── web3_client.py
│   │   └── contracts.py
│   ├── agent/                  # Core agent logic
│   │   ├── sense.py            # Sense phase
│   │   ├── act.py              # Act phase
│   │   ├── main_loop.py        # Main agent loop
│   │   ├── multi_user_manager.py   # Multi-user management
│   │   └── user_statistics.py      # Statistics tracking
│   ├── services/               # Background services
│   │   └── price_oracle.py     # Price oracle service
│   ├── external/               # External API clients
│   │   └── coingecko.py        # CoinGecko API client
│   ├── persistence/            # Data persistence
│   │   ├── database.py         # SQLite database operations
│   │   └── migrations.py       # Database migrations
│   └── ai/
│       └── brain.py            # AI decision engine (GPT-4)
├── test/                       # Test suite
│   ├── conftest.py
│   ├── test_multi_user_manager.py
│   ├── test_statistics.py
│   └── test_web3_client.py
├── abi/                        # Smart contract ABIs
│   ├── erc20.json
│   ├── tokos-lending.json
│   ├── agent-manager.json
│   └── mock-*.json
├── utils/
│   └── logger.py
├── requirements.txt
├── pytest.ini
├── ruff.toml
├── agent_state.db             # SQLite database file
└── .env
```

## 🌟 Key Features

### 🤖 Multi-User Agent Management
- **Concurrent Users**: Manage multiple users simultaneously
- **Individual Configurations**: Per-user settings and preferences
- **Agent State Tracking**: Persistent state management across restarts
- **Resource Isolation**: Each user's agent operates independently

### 💰 Real-Time Price Oracle
- **Hourly Updates**: Price data refreshed every hour from CoinGecko
- **Multi-Token Support**: ETH, WETH, USDC, USDT, BTC
- **Historical Data**: Price history with multiple timeframes
- **Caching System**: 5-minute in-memory cache for performance
- **Rate Limiting**: Intelligent API request throttling

### 📊 Comprehensive Analytics
- **Portfolio Tracking**: Real-time portfolio valuation
- **Performance Metrics**: PnL calculations and ROI tracking
- **Transaction History**: Complete audit trail of all actions
- **Risk Metrics**: Health factor monitoring and alerts
- **Statistical Analysis**: Detailed performance breakdowns

### 🧠 AI-Powered Decision Making
- **GPT-4 Integration**: Advanced AI reasoning for trading decisions
- **Sense-Think-Act Cycle**: Systematic decision-making process
- **Risk Assessment**: Automated risk evaluation and management
- **Strategy Optimization**: Dynamic strategy adjustments

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

**Core Dependencies:**
- `web3==7.6.0` - Ethereum blockchain interaction
- `fastapi==0.115.8` - Web API framework
- `openai>=1.0.0` - AI decision engine
- `langchain==0.3.17` - AI framework integration
- `pydantic==2.10.6` - Data validation

### 2. Configure Environment

Copy the template and fill in your values:

```bash
cp .env.template .env
```

Edit `.env` with:

```env
# Blockchain Configuration
PRIVATE_KEY=your_private_key_here
SOMNIA_RPC_URL=https://testnet.somnia.network
CHAIN_ID=50312

# Contract Addresses
WETH_ADDRESS=0x5545a535D0782f8EdcE4Fb3373F65EcA10954F0D
USDC_ADDRESS=0xe02314d2662427ce4e8497160E323fd279d3C263
TOKOS_LENDING_ADDRESS=your_tokos_lending_address
AUTONOMOUS_LIQUIDITY_MANAGER_ADDRESS=your_manager_address

# AI Configuration
OPENAI_API_KEY=your_openai_api_key
AI_MODEL=gpt-4o
AI_TEMPERATURE=0.3

# Price Oracle Configuration
COINGECKO_API_KEY=your_coingecko_api_key_optional
PRICE_UPDATE_INTERVAL=3600  # 1 hour in seconds

# Agent Configuration
LOOP_INTERVAL=60  # seconds between agent iterations
HEALTH_FACTOR_PANIC_THRESHOLD=1.3
REBALANCE_THRESHOLD=1.1
ELIX_ALLOCATION_PERCENT=0.8
TOKOS_ALLOCATION_PERCENT=0.9

# Logging
LOG_LEVEL=INFO
```

### 3. Database Setup

Initialize the SQLite database:

```bash
python manage_db.py --init
```

### 4. Add Contract ABIs

Place your contract ABI JSON files in the `abi/` directory:
- `agent-manager.json`
- `tokos-lending.json`
- `erc20.json`

You can extract these from Foundry build artifacts:
```bash
jq '.abi' out/AutonomousLiquidityManager.sol/AutonomousLiquidityManager.json > abi/agent-manager.json
jq '.abi' out/TokosLending.sol/TokosLending.json > abi/tokos-lending.json
```

## Running the Agent Service

### Start the Service

```bash
python main.py
```

The service will start on `http://localhost:8000`

- **API Docs**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health
- **Price Oracle Status**: http://localhost:8000/prices/oracle/status

### Stop the Service

Press `Ctrl+C` to gracefully stop all agents and shutdown.

## 🔗 API Endpoints

### Multi-User Management
- `POST /users/register` - Register new user for agent management
- `POST /users/{address}/config` - Update user configuration
- `POST /users/{address}/agent/start` - Start user's agent
- `POST /users/{address}/agent/stop` - Stop user's agent
- `GET /users/{address}/status` - Get user agent status
- `POST /users/{address}/execute-once` - Execute single iteration
- `GET /users/status` - Get all users status

### Statistics & Analytics
- `GET /users/{address}/statistics` - Complete user statistics
- `GET /users/{address}/performance` - Performance summary
- `GET /users/{address}/portfolio-history` - Portfolio time series
- `GET /users/{address}/transactions` - Transaction history
- `POST /users/{address}/set-initial-deposit` - Set PnL baseline
- `GET /statistics/global` - Global platform statistics

### Price Oracle
- `GET /prices/{symbol}` - Get current token price
- `GET /prices` - Get all current prices
- `GET /prices/{symbol}/history` - Get price history
- `GET /prices/oracle/status` - Get oracle service status
- `POST /prices/update` - Force price update
- `POST /prices/calculate-portfolio` - Calculate portfolio value

## 🏦 Supported Tokens

### Price Oracle Tokens
- **ETH**: Ethereum
- **WETH**: Wrapped Ethereum (tracks ETH price)
- **USDC**: USD Coin
- **USDT**: Tether USD
- **BTC**: Bitcoin

### Somnia Testnet Contracts
- **WETH**: `0x5545a535D0782f8EdcE4Fb3373F65EcA10954F0D`
- **USDC**: `0xe02314d2662427ce4e8497160E323fd279d3C263`

## 🤖 Agent Operations

### Sense Phase
The agent gathers comprehensive on-chain data:
- Wallet balances (STT, WETH, USDC)
- Current Elix/Kandel position status
- Tokos lending position (supplied, borrowed amounts)
- Health factor from Tokos lending protocol
- Market conditions and price data
- User account analytics

### Think Phase
The AI brain (GPT-4) analyzes data and makes decisions:
- **Risk Assessment**: Evaluates current portfolio risk
- **Health Factor Analysis**: Monitors lending position safety
- **Allocation Optimization**: Determines optimal fund allocation
- **Strategy Selection**: Chooses appropriate actions
- **Emergency Detection**: Identifies critical situations

The AI responds with structured JSON containing:
- Detailed reasoning for decisions
- List of actions to execute with parameters
- Risk assessment and confidence levels

### Act Phase
The executor carries out AI decisions:
- **Start/Close Kandel**: Market-making strategy management
- **Tokos Operations**: Supply, borrow, repay, withdraw
- **Emergency Actions**: Automatic position closure if needed
- **Rebalancing**: Portfolio optimization moves
- **Transaction Management**: Gas optimization and error handling

## 📋 Available Actions

| Action | Description | Parameters |
|--------|-------------|------------|
| `start_elix_kandel` | Start Kandel market making | `weth_amount`, `usdc_amount`, `spread_bps`, `price_points` |
| `close_elix_kandel` | Close Kandel position | None |
| `supply_tokos` | Supply assets to Tokos | `asset`, `amount` |
| `borrow_tokos` | Borrow from Tokos | `asset`, `amount` |
| `repay_tokos` | Repay borrowed assets | `asset`, `amount` |
| `withdraw_tokos` | Withdraw supplied assets | `asset`, `amount` |
| `emergency_withdraw` | Emergency exit all positions | None |
| `wait` | Skip this cycle | None |

## ⚙️ Configuration Parameters

### Agent Behavior
- `LOOP_INTERVAL`: Time between agent cycles (default: 60 seconds)
- `HEALTH_FACTOR_PANIC_THRESHOLD`: Emergency trigger (default: 1.3)
- `REBALANCE_THRESHOLD`: Rebalance trigger ratio (default: 1.1)

### Strategy Parameters
- `ELIX_ALLOCATION_PERCENT`: Funds for Elix (default: 0.8)
- `TOKOS_ALLOCATION_PERCENT`: Funds for Tokos (default: 0.9)
- `KANDEL_SPREAD_BPS`: Kandel spread in basis points (default: 50)
- `KANDEL_PRICE_POINTS`: Number of price points (default: 10)

### Price Oracle
- `PRICE_UPDATE_INTERVAL`: Update frequency (default: 3600 seconds)
- `COINGECKO_API_KEY`: Optional Pro API key for higher limits

### AI Configuration
- `AI_MODEL`: OpenAI model (default: gpt-4o)
- `AI_TEMPERATURE`: Creativity vs consistency (default: 0.3)

## 📊 Database Schema

The service uses SQLite with the following main tables:

### Users Table
- User registration and configuration
- Performance metrics and statistics
- Total iterations and action counts

### Agent States Table
- Current running state per user
- Last iteration data and decisions
- Sensor data snapshots

### Portfolio Snapshots Table
- Time-series portfolio data
- Balance tracking across tokens
- PnL calculations and health metrics

### Transactions Table
- Complete transaction history
- Gas usage and cost tracking
- Action parameters and outcomes

### Price Data Tables
- Current token prices
- Historical price data
- Market data (volume, market cap, changes)

## 🔒 Security Features

1. **Private Key Management**: Secure environment variable handling
2. **Health Factor Monitoring**: Continuous lending position safety
3. **Emergency Procedures**: Automatic liquidation protection
4. **Rate Limiting**: API request throttling for external services
5. **Error Handling**: Comprehensive error recovery and logging
6. **Data Persistence**: Reliable state management across restarts

## 📈 Development

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src

# Run specific test file
pytest test/test_multi_user_manager.py
```

### Code Quality

```bash
# Lint code
ruff check src/

# Format code
ruff format src/
```

### Database Management

```bash
# Initialize database
python manage_db.py --init

# Reset database
python manage_db.py --reset

# Backup database
python manage_db.py --backup
```

### Monitoring and Logs

Logs are written to both console and `agent.log` file. Each cycle shows:
- Current balances and positions
- AI reasoning and decisions
- Transaction hashes and results
- Performance metrics

## 🚀 Production Deployment

### Environment Setup
1. Use production RPC endpoints
2. Secure private key management
3. Configure proper logging levels
4. Set up monitoring and alerts

### Performance Considerations
- Price oracle caches data for 5 minutes
- Database uses indexes for query performance
- Concurrent user management with proper locking
- Memory-efficient historical data storage

## 🔧 Troubleshooting

### Common Issues

**"PRIVATE_KEY environment variable is required"**
- Ensure `.env` file exists with valid private key

**"Failed to connect to Somnia RPC"**
- Check `SOMNIA_RPC_URL` and network connectivity

**"CoinGecko API rate limited"**
- Consider using a Pro API key for higher limits
- Current free tier: 1 request per second

**"Failed to parse AI response as JSON"**
- AI occasionally returns malformed JSON
- Agent skips actions and retries next cycle

**"Contract call failed"**
- Verify contract addresses are correct
- Ensure contracts are deployed on Somnia testnet
- Check gas settings and wallet balance

### Database Issues

**"Database locked"**
- Multiple processes accessing database
- Use proper connection management

**"Table doesn't exist"**
- Run database initialization: `python manage_db.py --init`

## 📚 API Documentation

Full interactive API documentation is available at:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## 📄 License

MIT License - Built for the Somnia blockchain ecosystem.