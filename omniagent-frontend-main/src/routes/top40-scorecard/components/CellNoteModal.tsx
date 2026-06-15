import { FC, useState, useEffect } from 'react';
import { createPortal } from 'react-dom';
import { FiX, FiFileText, FiLoader, FiSave, FiTrash2 } from 'react-icons/fi';
import { useMetricNotes, useSaveMetricNote, useDeleteMetricNote } from '../hooks/useMetricNotes';
import { MetricNote } from '@services/top40Service';

interface CellNoteModalProps {
  isOpen: boolean;
  onClose: () => void;
  initiativeId: number;
  metricId: number;
  fieldName: string; // 'name', 'baseline', or 'target'
  fieldLabel: string; // Display name for the field
  isAdmin: boolean;
}

export const CellNoteModal: FC<CellNoteModalProps> = ({
  isOpen,
  onClose,
  initiativeId,
  metricId,
  fieldName,
  fieldLabel,
  isAdmin,
}) => {
  const [noteText, setNoteText] = useState('');
  const [isEditing, setIsEditing] = useState(false);

  // Fetch notes for this metric
  const { data: notes, isLoading, error } = useMetricNotes(initiativeId, metricId, isOpen);

  // Mutations
  const saveMutation = useSaveMetricNote(initiativeId, metricId);
  const deleteMutation = useDeleteMetricNote(initiativeId, metricId);

  // Find the note for this specific field
  // Handle both array format and potential wrapped format from backend
  const notesList = Array.isArray(notes) ? notes : [];
  const existingNote = notesList.find((n: MetricNote) => n.fieldName === fieldName);

  // Initialize note text when modal opens or existing note loads
  useEffect(() => {
    if (isOpen) {
      if (existingNote) {
        setNoteText(existingNote.noteText);
        setIsEditing(false);
      } else if (!isLoading) {
        // Only clear/reset if we're not loading (avoid flicker during refetch)
        setNoteText('');
        setIsEditing(isAdmin); // Auto-enable editing for admins when no note exists
      }
    }
  }, [isOpen, existingNote, isAdmin, isLoading]);

  if (!isOpen) return null;

  const handleSave = async () => {
    if (!noteText.trim()) {
      alert('Note text cannot be empty');
      return;
    }

    try {
      await saveMutation.mutateAsync({ fieldName, noteText: noteText.trim() });
      // Cache is updated automatically by mutation hook
      setIsEditing(false);
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Failed to save note');
    }
  };

  const handleDelete = async () => {
    if (!existingNote) return;

    const confirmed = window.confirm(
      `Are you sure you want to delete the note for "${fieldLabel}"?\n\nThis action cannot be undone.`
    );
    if (!confirmed) return;

    try {
      await deleteMutation.mutateAsync(fieldName);
      // Cache is updated automatically by mutation hook
      setNoteText('');
      setIsEditing(false);
      onClose(); // Close modal after delete
    } catch (err) {
      alert(err instanceof Error ? err.message : 'Failed to delete note');
    }
  };

  const handleCancel = () => {
    if (existingNote) {
      setNoteText(existingNote.noteText);
      setIsEditing(false);
    } else {
      setNoteText('');
      onClose();
    }
  };

  const formatTimestamp = (ts: string | null | undefined) => {
    if (!ts) return 'Unknown';

    // Clean up common backend timestamp issues
    let cleanedTs = String(ts).trim();

    // Remove trailing Z if there's already a timezone offset
    cleanedTs = cleanedTs.replace(/([+-]\d{2}:\d{2})Z$/, '$1');

    try {
      const date = new Date(cleanedTs);
      if (Number.isNaN(date.getTime())) {
        console.warn('Invalid timestamp from backend:', ts);
        return 'Invalid Date';
      }
      return `${date.toLocaleString('en-SG', {
        timeZone: 'Asia/Singapore',
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })  } SGT`;
    } catch (err) {
      console.warn('Error parsing timestamp:', ts, err);
      return 'Invalid Date';
    }
  };

  const isSaving = saveMutation.isPending;
  const isDeleting = deleteMutation.isPending;
  const canEdit = isAdmin && !isSaving && !isDeleting;

  return createPortal(
    <div className="fixed inset-0 z-[10000] flex items-center justify-center p-4">
      <div
        className="absolute inset-0 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="relative w-full max-w-2xl bg-white dark:bg-slate-800 rounded-xl shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200 dark:border-slate-700">
          <div className="flex items-center gap-3">
            <FiFileText className="h-5 w-5 text-blue-600 dark:text-blue-400" />
            <h3 className="text-lg font-bold text-gray-900 dark:text-white">
              Cell Note: {fieldLabel}
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 rounded"
            disabled={isSaving || isDeleting}
          >
            <FiX className="h-5 w-5" />
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {isLoading && (
            <div className="flex items-center justify-center py-12">
              <FiLoader className="h-6 w-6 animate-spin text-blue-600 dark:text-blue-400" />
              <span className="ml-3 text-gray-600 dark:text-gray-300">Loading notes...</span>
            </div>
          )}

          {error && (
            <div className="bg-red-50 dark:bg-red-900/20 rounded-lg border border-red-200 dark:border-red-700 p-4">
              <p className="text-sm text-red-800 dark:text-red-300">
                Failed to load notes: {error instanceof Error ? error.message : 'Unknown error'}
              </p>
            </div>
          )}

          {!isLoading && !error && (
            <>
              {/* Note metadata */}
              {existingNote && (
                <div className="mb-4 text-xs text-gray-600 dark:text-gray-400 space-y-1">
                  {existingNote.createdBy && existingNote.createdAt && (
                    <div>
                      Created by <span className="font-medium text-blue-600 dark:text-blue-400">{existingNote.createdBy}</span> on {formatTimestamp(existingNote.createdAt)}
                    </div>
                  )}
                  {existingNote.updatedAt && existingNote.updatedAt !== existingNote.createdAt && existingNote.updatedBy && (
                    <div>
                      Last updated by <span className="font-medium text-blue-600 dark:text-blue-400">{existingNote.updatedBy}</span> on {formatTimestamp(existingNote.updatedAt)}
                    </div>
                  )}
                </div>
              )}

              {/* Note content */}
              {isEditing ? (
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Note Text
                  </label>
                  <textarea
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    placeholder="Add a note for this cell (e.g., data source, calculation method, assumptions)..."
                    className="w-full h-40 px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 dark:bg-slate-700 dark:text-white resize-vertical"
                    disabled={isSaving}
                    autoFocus
                  />
                  <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
                    Tip: Use notes to document data sources, calculation methods, assumptions, or any context that helps others understand this field.
                  </p>
                </div>
              ) : existingNote ? (
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                    Note Text
                  </label>
                  <div className="bg-gray-50 dark:bg-slate-900/50 rounded-lg border border-gray-200 dark:border-slate-700 p-4 whitespace-pre-wrap break-words">
                    {existingNote.noteText}
                  </div>
                </div>
              ) : (
                <div className="text-center py-12">
                  <FiFileText className="h-12 w-12 text-gray-300 dark:text-gray-600 mx-auto mb-3" />
                  <p className="text-gray-600 dark:text-gray-400 mb-2">No note available for this field.</p>
                  {!isAdmin && (
                    <p className="text-sm text-gray-500 dark:text-gray-500">
                      Only admins can add notes.
                    </p>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between px-6 py-4 border-t border-gray-200 dark:border-slate-700 bg-gray-50 dark:bg-slate-900">
          <div>
            {/* Delete button (only for admins with existing notes) */}
            {canEdit && existingNote && !isEditing && (
              <button
                onClick={handleDelete}
                disabled={isDeleting}
                className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium text-red-700 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 rounded-lg transition-colors disabled:opacity-50"
              >
                {isDeleting ? (
                  <>
                    <FiLoader className="h-4 w-4 animate-spin" />
                    Deleting...
                  </>
                ) : (
                  <>
                    <FiTrash2 className="h-4 w-4" />
                    Delete Note
                  </>
                )}
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            {/* Cancel button */}
            {isEditing ? (
              <button
                onClick={handleCancel}
                disabled={isSaving}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors"
              >
                Cancel
              </button>
            ) : (
              <button
                onClick={onClose}
                className="px-4 py-2 text-sm font-medium text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-slate-700 rounded-lg transition-colors"
              >
                Close
              </button>
            )}

            {/* Edit/Save button (only for admins) */}
            {canEdit && (
              <>
                {isEditing ? (
                  <button
                    onClick={handleSave}
                    disabled={isSaving || !noteText.trim()}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {isSaving ? (
                      <>
                        <FiLoader className="h-4 w-4 animate-spin" />
                        Saving...
                      </>
                    ) : (
                      <>
                        <FiSave className="h-4 w-4" />
                        Save Note
                      </>
                    )}
                  </button>
                ) : existingNote ? (
                  <button
                    onClick={() => setIsEditing(true)}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg transition-colors"
                  >
                    Edit Note
                  </button>
                ) : (
                  <button
                    onClick={() => setIsEditing(true)}
                    className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium rounded-lg transition-colors"
                  >
                    Add Note
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>,
    document.body
  );
};
