import { FC, useState, useRef } from 'react';
import { FiEdit2 } from 'react-icons/fi';
import type { NotificationTemplate } from '@services/top40Service';

interface TemplateEditorProps {
  template: NotificationTemplate;
  onSave: (templateType: string, content: string) => void;
  saving: boolean;
}

const TEMPLATE_LABELS: Record<string, string> = {
  'manual_reminder': 'Manual Reminder (Compliance Tab)',
  '7d_reminder': 'Automated Reminder - 7 Days Before Deadline',
  '3d_reminder': 'Automated Reminder - 3 Days Before Deadline',
  '1d_reminder': 'Automated Reminder - 1 Day Before Deadline',
  'dayof_reminder': 'Automated Reminder - Deadline Day',
  'snapshot_notification': 'Snapshot Publication Notification',
  'slack_template_reminder': 'Slack Channel Reminder Template',
  'slack_template_snapshot': 'Slack Snapshot Template',
};

const AVAILABLE_VARIABLES: Record<string, string[]> = {
  'manual_reminder': ['initiativeName', 'missingItems', 'deadlineDate', 'updateFormLink'],
  '7d_reminder': ['initiativeName', 'missingItems', 'deadlineDate', 'updateFormLink'],
  '3d_reminder': ['initiativeName', 'missingItems', 'deadlineDate', 'updateFormLink'],
  '1d_reminder': ['initiativeName', 'missingItems', 'deadlineDate', 'updateFormLink'],
  'dayof_reminder': ['initiativeName', 'missingItems', 'deadlineDate', 'updateFormLink'],
  'snapshot_notification': ['cycleName', 'period', 'publishedTime', 'totalInitiatives', 'completedCount', 'completionRate', 'incompleteCount', 'viewSnapshotLink'],
  'slack_template_reminder': ['cycle_name', 'deadline_date', 'due_date', 'days_remaining', 'initiative_count', 'initiative_list', 'tracker_link'],
  'slack_template_snapshot': ['cycleName', 'period', 'publishedTime', 'totalInitiatives', 'completedCount', 'completionRate', 'incompleteCount', 'viewSnapshotLink'],
};

export const TemplateEditor: FC<TemplateEditorProps> = ({ template, onSave, saving }) => {
  const [isEditing, setIsEditing] = useState(false);
  const [content, setContent] = useState(template.templateContent);
  const [showVariables, setShowVariables] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const label = TEMPLATE_LABELS[template.templateType] || template.templateType;
  const variables = AVAILABLE_VARIABLES[template.templateType] || [];

  const handleSave = () => {
    onSave(template.templateType, content);
    setIsEditing(false);
  };

  const handleCancel = () => {
    setContent(template.templateContent);
    setIsEditing(false);
  };

  const insertVariable = (varName: string) => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    const start = textarea.selectionStart;
    const end = textarea.selectionEnd;
    const text = content;
    const before = text.substring(0, start);
    const after = text.substring(end);
    const variable = `{{${varName}}}`;

    const newContent = before + variable + after;
    setContent(newContent);

    // Set cursor position after inserted variable
    setTimeout(() => {
      textarea.focus();
      const newPosition = start + variable.length;
      textarea.setSelectionRange(newPosition, newPosition);
    }, 0);
  };

  return (
    <div className="border border-gray-200 dark:border-slate-700 rounded-lg p-4 bg-white dark:bg-slate-900">
      <div className="flex items-center justify-between mb-2">
        <h4 className="font-medium text-gray-900 dark:text-white">{label}</h4>
        <div className="flex gap-2">
          <button
            onClick={() => setShowVariables(!showVariables)}
            className="text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300"
          >
            {showVariables ? 'Hide' : 'Show'} Variables
          </button>
          {!isEditing && (
            <button
              onClick={() => setIsEditing(true)}
              className="text-xs text-indigo-600 dark:text-indigo-400 hover:text-indigo-700 dark:hover:text-indigo-300 inline-flex items-center gap-1"
            >
              <FiEdit2 className="h-3 w-3" /> Edit
            </button>
          )}
        </div>
      </div>

      {showVariables && (
        <div className="mb-3 p-2 bg-gray-50 dark:bg-slate-800 rounded text-xs">
          <strong className="text-gray-700 dark:text-gray-300">Available variables:</strong>
          <div className="flex flex-wrap gap-1 mt-1">
            {variables.map((v) => (
              <code
                key={v}
                className="bg-white dark:bg-slate-900 px-2 py-0.5 rounded border border-gray-300 dark:border-slate-600 cursor-pointer hover:bg-indigo-50 dark:hover:bg-indigo-900/20 text-gray-800 dark:text-gray-200"
                onClick={() => isEditing && insertVariable(v)}
                title={isEditing ? `Click to insert {{${v}}}` : ''}
              >
                {`{{${v}}}`}
              </code>
            ))}
          </div>
          {isEditing && (
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">
              Click a variable to insert it at cursor position
            </p>
          )}
        </div>
      )}

      {isEditing ? (
        <>
          <textarea
            ref={textareaRef}
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={10}
            className="w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-lg font-mono text-sm bg-white dark:bg-slate-800 text-gray-900 dark:text-white focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
            placeholder="Enter template content with {{variables}}"
          />
          <div className="flex gap-2 mt-2">
            <button
              onClick={handleSave}
              disabled={saving}
              className="px-3 py-1.5 bg-indigo-600 text-white text-sm rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {saving ? 'Saving...' : 'Save Template'}
            </button>
            <button
              onClick={handleCancel}
              disabled={saving}
              className="px-3 py-1.5 border border-gray-300 dark:border-slate-600 text-gray-700 dark:text-gray-300 text-sm rounded-lg hover:bg-gray-50 dark:hover:bg-slate-800"
            >
              Cancel
            </button>
          </div>
        </>
      ) : (
        <pre className="text-xs bg-gray-50 dark:bg-slate-800 p-3 rounded overflow-x-auto whitespace-pre-wrap text-gray-800 dark:text-gray-200 border border-gray-200 dark:border-slate-700">
          {template.templateContent}
        </pre>
      )}
    </div>
  );
};
