import { FC } from 'react';
import { NoteIndicator } from './NoteIndicator';
import { useMetricNotes } from '../hooks/useMetricNotes';

interface MetricNoteIndicatorProps {
  initiativeId: number;
  metricId: number;
  fieldName: string;
  fieldLabel: string;
  isAdmin: boolean;
  onOpenModal: () => void;
}

export const MetricNoteIndicator: FC<MetricNoteIndicatorProps> = ({
  initiativeId,
  metricId,
  fieldName,
  isAdmin,
  onOpenModal,
}) => {
  const { data: notes } = useMetricNotes(initiativeId, metricId, true);

  // Find the note for this specific field
  const notesList = Array.isArray(notes) ? notes : [];
  const note = notesList.find((n) => n.fieldName === fieldName);

  return (
    <NoteIndicator
      note={note}
      onClick={onOpenModal}
      isAdmin={isAdmin}
    />
  );
};
