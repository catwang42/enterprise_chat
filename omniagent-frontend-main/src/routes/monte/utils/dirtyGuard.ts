import { useGraphStore } from '../store/graphStore';

/** @returns true if the caller may proceed (no unsaved edits, or user confirmed discard). */
export function confirmDiscardUnsavedChanges(): boolean {
  const { isDirty } = useGraphStore.getState();
  if (!isDirty) return true;
  // eslint-disable-next-line no-alert
  return window.confirm(
    'You have unsaved changes on this project. Discard them and continue?',
  );
}
