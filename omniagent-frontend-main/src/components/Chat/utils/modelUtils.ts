import { StateUtils, SetString } from '@src/types/chat';
import { ModelOption } from '@src/components/ModelSelector';
import { getMaxTemperatureForProvider, convertToModelSelection, modelSupportsTemperatureChanges } from '@src/utils/chat/ModelUtils';

// Re-export pure utilities for backward compatibility
export { getMaxTemperatureForProvider, convertToModelSelection, modelSupportsTemperatureChanges };

// Form and Input Handling Functions

export const resetInputState = (
  setInput: SetString,
  setAttachments: React.Dispatch<React.SetStateAction<any[]>>
) => {
  setInput('');
  StateUtils.clearAttachments(setAttachments);
};
