"""Preview and confirm a local Mosaic import through Kodi's native dialog."""

from . import migration


def import_canvas(store, legacy_profile, dialog):
    if store.path is None:
        raise migration.MigrationError('Tessera has no local profile directory.')
    target_paths = (store.path, store.backup_path, *store.prior_paths,
                    store.legacy.path, store.legacy.backup_path, store.path.parent / 'settings.xml')
    if any(path is not None and (path.exists() or path.is_symlink()) for path in target_paths):
        raise migration.MigrationError('A Tessera layout or settings already exist. Import leaves them in place.')
    use_backup = False
    try:
        book, details = migration.inspect_legacy(legacy_profile)
    except migration.MigrationError as original:
        try:
            book, details = migration.inspect_legacy(legacy_profile, use_backup=True)
        except migration.MigrationError:
            raise original from None
        use_backup = True
    tiles = sum(len(page.grid.tiles) for page in book.pages)
    source = 'the last saved Mosaic backup' if use_backup else 'the saved Mosaic layout'
    message = f'Copy {len(book.pages)} pages and {tiles} tiles from {source}?\nThe original layout data stays in place.'
    if not dialog.yesno('Import Mosaic layout', message):
        return None
    return migration.import_legacy(store, legacy_profile, use_backup=use_backup, expected=details)
