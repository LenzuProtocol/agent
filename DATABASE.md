# Agent Database Persistence

This document explains how the agent uses SQLite for state persistence, allowing it to continue monitoring after restarts.

## Overview

The agent now saves all critical state to a SQLite database (`agent_state.db`), including:

- **User registrations** and configurations
- **Agent running states** and iteration counts  
- **Portfolio snapshots** (time-series financial data)
- **Transaction records** (agent-executed transactions)
- **System state** (global configuration)

## Database Schema

### Core Tables

- **`users`** - Registered users and their settings
- **`agent_states`** - Current agent running state per user
- **`portfolio_snapshots`** - Historical portfolio data
- **`transactions`** - Transaction execution records
- **`system_state`** - Global system configuration

## Automatic Persistence

The agent automatically:

1. **Restores state on startup** - Loads all users and their last known states
2. **Saves state periodically** - Every 10 iterations and on shutdown
3. **Persists all data** - Snapshots and transactions are saved immediately

## Database Management

Use the included CLI tool for database operations:

```bash
# Initialize database (idempotent)
./manage_db.py init

# Create backup
./manage_db.py backup

# Show statistics
./manage_db.py stats

# Run maintenance (cleanup old data, vacuum, backup)
./manage_db.py maintenance

# Restore from backup
./manage_db.py restore backups/agent_state_backup_20241104_095607.db
```

### Available Commands

- `init` - Initialize database schema
- `backup` - Create timestamped backup
- `restore <file>` - Restore from backup
- `stats` - Show database statistics
- `vacuum` - Optimize database
- `cleanup` - Remove old backups
- `maintenance` - Full maintenance routine

## Configuration

### Database Path

Default: `agent_state.db` (in current directory)

Can be customized when creating the database instance:

```python
from src.persistence import get_database

db = get_database("custom_path.db")
```

### Memory vs Database

- **In-memory**: Recent data (last 50-100 records) for fast access
- **Database**: All historical data for persistence and longer queries

## Data Retention

- **Portfolio snapshots**: Limited to 100 most recent in memory, unlimited in DB
- **Transactions**: Limited to 50 most recent in memory, unlimited in DB  
- **Old data cleanup**: Automatic cleanup of data older than 30 days (keeping minimum records)

## Performance Optimizations

- **Batch operations**: Updates saved every 10 iterations to reduce I/O
- **Indexed queries**: Database indexes on user_address and timestamp
- **Connection pooling**: Thread-safe connection management
- **Memory limits**: Limited in-memory storage prevents memory issues

## Recovery

### After Restart

The agent automatically:

1. Connects to existing database
2. Restores all user registrations
3. Loads last known agent states
4. Resumes from where it left off

### After Crash

- All committed data is preserved
- Agents restart in stopped state (never auto-start)
- Last iteration data is available
- Statistics and history are intact

### Manual Recovery

```bash
# Check database status
./manage_db.py stats

# Create backup before recovery
./manage_db.py backup

# Run maintenance if needed
./manage_db.py maintenance
```

## Best Practices

1. **Regular backups**: Run `./manage_db.py backup` before major changes
2. **Monitor disk space**: Database grows with usage
3. **Periodic maintenance**: Run `./manage_db.py maintenance` weekly
4. **Keep backups**: Automatic cleanup keeps 30 days of backups

## Troubleshooting

### Database Corruption

```bash
# Create backup first
./manage_db.py backup

# Try vacuum to fix minor issues
./manage_db.py vacuum

# Restore from backup if needed
./manage_db.py restore backups/latest_backup.db
```

### Performance Issues

```bash
# Check database size and stats
./manage_db.py stats

# Clean old data and optimize
./manage_db.py maintenance
```

### Migration Issues

The database schema is created automatically on first run. If you need to reset:

```bash
# Backup current data
./manage_db.py backup

# Remove database file (loses all data!)
rm agent_state.db

# Initialize fresh database
./manage_db.py init
```

## File Structure

```
agent/
├── agent_state.db          # Main database file
├── backups/                # Automatic backups
│   ├── agent_state_backup_20241104_095607.db
│   └── agent_state_backup_20241103_143022.db
├── manage_db.py           # Database management CLI
└── src/persistence/       # Database code
    ├── __init__.py
    ├── database.py        # Core database operations  
    └── migrations.py      # Backup/maintenance utilities
```

This persistence system ensures your agent can seamlessly continue monitoring after any restart or crash, maintaining all user data and execution history.