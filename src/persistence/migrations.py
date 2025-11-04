"""
Database migrations and initialization
"""

import logging
from pathlib import Path

from .database import get_database

logger = logging.getLogger(__name__)


def initialize_database(db_path: str = "agent_state.db") -> bool:
    """
    Initialize the database with required schema
    This function is idempotent and can be called multiple times safely
    """
    try:
        get_database(db_path)
        logger.info(f"Database initialized successfully at {db_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}", exc_info=True)
        return False


def backup_database(db_path: str = "agent_state.db", backup_dir: str = "backups") -> str:
    """
    Create a backup of the database

    Returns:
        str: Path to the backup file
    """
    import shutil
    from datetime import datetime

    try:
        backup_path = Path(backup_dir)
        backup_path.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        db_name = Path(db_path).stem
        backup_file = backup_path / f"{db_name}_backup_{timestamp}.db"

        if Path(db_path).exists():
            shutil.copy2(db_path, backup_file)
            logger.info(f"Database backed up to: {backup_file}")
            return str(backup_file)
        else:
            logger.warning(f"Database file {db_path} does not exist, no backup created")
            return ""

    except Exception as e:
        logger.error(f"Failed to backup database: {e}", exc_info=True)
        return ""


def restore_database(backup_file: str, db_path: str = "agent_state.db") -> bool:
    """
    Restore database from backup

    Args:
        backup_file: Path to backup file
        db_path: Path where to restore the database

    Returns:
        bool: Success status
    """
    import shutil

    try:
        if not Path(backup_file).exists():
            logger.error(f"Backup file {backup_file} does not exist")
            return False

        if Path(db_path).exists():
            current_backup = backup_database(db_path)
            logger.info(f"Current database backed up to: {current_backup}")

        shutil.copy2(backup_file, db_path)
        logger.info(f"Database restored from: {backup_file}")

        return initialize_database(db_path)

    except Exception as e:
        logger.error(f"Failed to restore database: {e}", exc_info=True)
        return False


def cleanup_old_backups(backup_dir: str = "backups", keep_days: int = 30) -> int:
    """
    Clean up old backup files

    Args:
        backup_dir: Directory containing backups
        keep_days: Number of days to keep backups

    Returns:
        int: Number of files deleted
    """
    import time

    try:
        backup_path = Path(backup_dir)
        if not backup_path.exists():
            return 0

        cutoff_time = time.time() - (keep_days * 24 * 3600)
        deleted_count = 0

        for backup_file in backup_path.glob("*_backup_*.db"):
            if backup_file.stat().st_mtime < cutoff_time:
                backup_file.unlink()
                deleted_count += 1
                logger.info(f"Deleted old backup: {backup_file}")

        logger.info(f"Cleaned up {deleted_count} old backup files")
        return deleted_count

    except Exception as e:
        logger.error(f"Failed to cleanup old backups: {e}", exc_info=True)
        return 0


def get_database_stats(db_path: str = "agent_state.db") -> dict:
    """
    Get database statistics

    Returns:
        dict: Database statistics
    """
    try:
        db = get_database(db_path)

        with db.get_connection() as conn:
            stats = {}

            tables = [
                "users",
                "agent_states",
                "portfolio_snapshots",
                "transactions",
                "system_state",
            ]

            for table in tables:
                cursor = conn.execute(f"SELECT COUNT(*) FROM {table}")
                stats[f"{table}_count"] = cursor.fetchone()[0]

            if Path(db_path).exists():
                stats["file_size_bytes"] = Path(db_path).stat().st_size
                stats["file_size_mb"] = stats["file_size_bytes"] / (1024 * 1024)
            else:
                stats["file_size_bytes"] = 0
                stats["file_size_mb"] = 0

            cursor = conn.execute("SELECT MIN(timestamp) FROM portfolio_snapshots")
            row = cursor.fetchone()
            stats["oldest_snapshot"] = row[0] if row[0] else None

            cursor = conn.execute("SELECT MAX(timestamp) FROM portfolio_snapshots")
            row = cursor.fetchone()
            stats["newest_snapshot"] = row[0] if row[0] else None

            return stats

    except Exception as e:
        logger.error(f"Failed to get database stats: {e}", exc_info=True)
        return {}


def vacuum_database(db_path: str = "agent_state.db") -> bool:
    """
    Run VACUUM on database to reclaim space and optimize

    Returns:
        bool: Success status
    """
    try:
        db = get_database(db_path)

        with db.get_connection() as conn:
            logger.info("Running database VACUUM...")
            conn.execute("VACUUM")
            logger.info("Database VACUUM completed")

        return True

    except Exception as e:
        logger.error(f"Failed to vacuum database: {e}", exc_info=True)
        return False


def maintenance_routine(db_path: str = "agent_state.db") -> dict:
    """
    Run routine database maintenance

    Returns:
        dict: Maintenance results
    """
    results = {
        "backup_created": False,
        "old_data_cleaned": False,
        "old_backups_cleaned": 0,
        "vacuum_completed": False,
        "stats": {},
    }

    try:
        logger.info("Starting database maintenance routine...")

        backup_file = backup_database(db_path)
        results["backup_created"] = bool(backup_file)

        db = get_database(db_path)
        results["old_data_cleaned"] = db.cleanup_old_data(days=30)

        results["old_backups_cleaned"] = cleanup_old_backups(keep_days=30)

        results["vacuum_completed"] = vacuum_database(db_path)

        results["stats"] = get_database_stats(db_path)

        logger.info("Database maintenance routine completed successfully")

    except Exception as e:
        logger.error(f"Database maintenance routine failed: {e}", exc_info=True)

    return results
