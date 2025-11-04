#!/usr/bin/env python3
"""
Database management CLI tool for the agent
"""

import argparse
import json
import logging
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.persistence import (
    backup_database,
    cleanup_old_backups,
    get_database_stats,
    initialize_database,
    maintenance_routine,
    restore_database,
    vacuum_database,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


def init_db(args):
    """Initialize database"""
    success = initialize_database(args.db_path)
    if success:
        print(f"✅ Database initialized at {args.db_path}")
    else:
        print(f"❌ Failed to initialize database at {args.db_path}")
        sys.exit(1)


def backup_db(args):
    """Create database backup"""
    backup_file = backup_database(args.db_path, args.backup_dir)
    if backup_file:
        print(f"✅ Database backed up to {backup_file}")
    else:
        print("❌ Failed to create backup")
        sys.exit(1)


def restore_db(args):
    """Restore database from backup"""
    success = restore_database(args.backup_file, args.db_path)
    if success:
        print(f"✅ Database restored from {args.backup_file}")
    else:
        print(f"❌ Failed to restore database from {args.backup_file}")
        sys.exit(1)


def cleanup_db(args):
    """Cleanup old data and backups"""
    deleted = cleanup_old_backups(args.backup_dir, args.keep_days)
    print(f"✅ Cleaned up {deleted} old backup files")


def stats_db(args):
    """Show database statistics"""
    stats = get_database_stats(args.db_path)
    if stats:
        print("📊 Database Statistics:")
        print(json.dumps(stats, indent=2, default=str))
    else:
        print("❌ Failed to get database statistics")


def vacuum_db(args):
    """Vacuum database"""
    success = vacuum_database(args.db_path)
    if success:
        print("✅ Database vacuum completed")
    else:
        print("❌ Failed to vacuum database")
        sys.exit(1)


def maintenance_db(args):
    """Run maintenance routine"""
    results = maintenance_routine(args.db_path)

    print("🔧 Maintenance Results:")
    print(f"  • Backup created: {'✅' if results['backup_created'] else '❌'}")
    print(f"  • Old data cleaned: {'✅' if results['old_data_cleaned'] else '❌'}")
    print(f"  • Old backups cleaned: {results['old_backups_cleaned']} files")
    print(f"  • Vacuum completed: {'✅' if results['vacuum_completed'] else '❌'}")

    if results["stats"]:
        print("\n📊 Final Statistics:")
        print(json.dumps(results["stats"], indent=2, default=str))


def main():
    parser = argparse.ArgumentParser(description="Database management tool for the agent")
    parser.add_argument("--db-path", default="agent_state.db", help="Path to database file")

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    init_parser = subparsers.add_parser("init", help="Initialize database")
    init_parser.set_defaults(func=init_db)

    backup_parser = subparsers.add_parser("backup", help="Create database backup")
    backup_parser.add_argument("--backup-dir", default="backups", help="Backup directory")
    backup_parser.set_defaults(func=backup_db)

    restore_parser = subparsers.add_parser("restore", help="Restore database from backup")
    restore_parser.add_argument("backup_file", help="Backup file to restore from")
    restore_parser.set_defaults(func=restore_db)

    cleanup_parser = subparsers.add_parser("cleanup", help="Cleanup old backups")
    cleanup_parser.add_argument("--backup-dir", default="backups", help="Backup directory")
    cleanup_parser.add_argument("--keep-days", type=int, default=30, help="Days to keep backups")
    cleanup_parser.set_defaults(func=cleanup_db)

    stats_parser = subparsers.add_parser("stats", help="Show database statistics")
    stats_parser.set_defaults(func=stats_db)

    vacuum_parser = subparsers.add_parser("vacuum", help="Vacuum database")
    vacuum_parser.set_defaults(func=vacuum_db)

    maintenance_parser = subparsers.add_parser("maintenance", help="Run maintenance routine")
    maintenance_parser.set_defaults(func=maintenance_db)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    try:
        args.func(args)
    except Exception as e:
        logger.error(f"Command failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
