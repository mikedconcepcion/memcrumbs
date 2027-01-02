"""Opening the index: the file under the project's `.memcrumbs/`, a cache made from the files and never the truth."""
import time
from contextlib import contextmanager

from memcrumbs import cites, engines, indexer
from memcrumbs.engine import EngineFailed, IndexBroken, Locked

BROKEN_RETRIES = 5


def open_store(project, broken_ok=False):
    """Open the index; a broken one is set aside and rebuilt (it is a cache). Returns (store, why-stale).

    "Broken" can be a moment in another process's work (a file being created), so it is retried first, and an
    index whose files change meanwhile is never set aside."""
    choice = engines.choose(project)
    err, before = None, engines.marks(project, choice)
    for i in range(BROKEN_RETRIES):
        try:
            return engines.open_index(project, choice), None
        except Locked as e:
            return None, "index locked: %s" % e
        except IndexBroken as e:
            err = e
            if broken_ok:
                return None, str(e)
            time.sleep(0.05 * (i + 1))
    if engines.marks(project, choice) != before:
        raise SystemExit("memcrumbs: the index is being written by another process (%s); try again in a moment"
                         % err)
    _set_aside(project, choice, err)
    return engines.open_index(project, choice), None


def _set_aside(project, choice, err):
    try:
        engines.set_aside(project, choice)
    except OSError:
        raise SystemExit("memcrumbs: the index is broken (%s) and in use; close other memcrumbs processes "
                         "and run: memcrumbs index --full" % err)


def _refreshed(project, api, force, wait):
    """(store, what the refresh did). Damage that shows only when the index is read whole is met here, and so is a
    program that does not run: SQLite takes over, and `doctor` says why."""
    if force:
        engines.forget_failure(project)
    for _ in range(4):
        store, why = open_store(project)
        if store is None:
            raise SystemExit("memcrumbs: %s; try again in a moment" % why)
        try:
            store.warm()                                 # it starts while the files are looked through
            did = indexer.refresh(project, api, store, force=force, wait=wait)
            store.ready()
            return store, did
        except IndexBroken as e:
            store.close()
            _set_aside(project, engines.choose(project), e)
        except EngineFailed as e:
            store.close()
            engines.note_failure(project, e)
        except BaseException:
            store.close()
            raise
    raise SystemExit("memcrumbs: the index cannot be opened; memcrumbs doctor says why")


@contextmanager
def fresh(project, api, force=False, wait=0.25):
    """(store, what the refresh did): the index opened, with the files that changed read again."""
    store, did = _refreshed(project, api, force, wait)
    try:
        yield store, did
    except EngineFailed as e:                            # its program ended while it was asked
        engines.note_failure(project, e)
        raise
    except IndexBroken as e:                             # a file that is read only when it is asked for
        store.close()
        _set_aside(project, engines.choose(project), e)
        raise
    finally:
        store.close()


def cited(project):
    """For `outline`: the wiki's citations of a file, from the existing index (no refresh, no new index)."""
    if project is None or not engines.built(project):
        return None

    def cited_by(path):
        try:
            store = engines.open_index(project)
        except (IndexBroken, Locked):
            return ""
        try:
            return cites.summary(store, project, path)
        except Exception:                            # an index mid-rebuild: no footer
            return ""
        finally:
            store.close()
    return cited_by
