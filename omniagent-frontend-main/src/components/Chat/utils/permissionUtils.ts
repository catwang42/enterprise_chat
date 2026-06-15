import {
  ModelSelectionPermission,
  EnvironmentUtils,
  ErrorHandler,
} from '@src/types/chat';
import { ModelOption, AVAILABLE_MODELS } from '@src/components/ModelSelector';
import { TemperatureSelectionPermission } from '@src/components/TemperatureSelector';
import {
  getModelSelectionPermissions,
  getExtendedThinkingSelectionPermissions,
} from '@src/services/chatService';
import { getBaseUrl } from '@helpers/utilsHelper';

// Fetch model selection permissions
export const fetchModelSelectionPermissions = async (
  agentName: string | undefined,
  setModelSelectionPermissions: React.Dispatch<
    React.SetStateAction<ModelSelectionPermission | null>
  >,
  setSelectedModel: React.Dispatch<React.SetStateAction<ModelOption>>,
  setPermissionsLoading: React.Dispatch<React.SetStateAction<boolean>>,
) => {
  // Default permissions - insights_generation (Insights Lab) should always be open to all users
  const getDefaultPermissions = () => ({
    can_change_model: !agentName || agentName === 'insights_generation',
    username: '',
  });

  if (!agentName) {
    // If no agent name provided, assume full permissions (backward compatibility)
    setModelSelectionPermissions(getDefaultPermissions());
    return;
  }

  setPermissionsLoading(true);
  try {
    const permissions = await getModelSelectionPermissions(agentName);
    if (permissions) {
      setModelSelectionPermissions(permissions);

      // If there's a locked model, set the selected model to the locked model (for both admins and regular users)
      if (permissions.locked_model) {
        const lockedModel = AVAILABLE_MODELS.find(
          (model) => model.id === permissions.locked_model?.model_id,
        );
        if (lockedModel) {
          console.log('🔒 Setting UI to show locked model:', {
            lockedModelId: permissions.locked_model.model_id,
            lockedModelName: lockedModel.name,
            canChangeModel: permissions.can_change_model,
          });
          setSelectedModel(lockedModel);
        } else {
          console.warn(
            '⚠️ Locked model not found in AVAILABLE_MODELS:',
            permissions.locked_model?.model_id,
          );
        }
      }
    } else {
      // If API returns null, use default permissions
      setModelSelectionPermissions(getDefaultPermissions());
    }
  } catch (error) {
    console.error('Error fetching model selection permissions:', error);
    // Default permissions on error
    setModelSelectionPermissions(getDefaultPermissions());
  } finally {
    setPermissionsLoading(false);
  }
};

// Fetch extended thinking permissions
export const fetchExtendedThinkingPermissions = async (
  agentName: string | undefined,
  setCanChangeExtendedThinking: React.Dispatch<React.SetStateAction<boolean>>,
  setIsAdmin: React.Dispatch<React.SetStateAction<boolean>>,
  setEnableExtendedThinking: React.Dispatch<React.SetStateAction<boolean>>,
  setThinkingBudgetTokens: React.Dispatch<React.SetStateAction<number>>,
) => {
  if (!agentName) {
    // If no agent name provided, assume full permissions (backward compatibility)
    setCanChangeExtendedThinking(true);
    return;
  }

  try {
    const permissions =
      await getExtendedThinkingSelectionPermissions(agentName);
    if (permissions) {
      setCanChangeExtendedThinking(permissions.can_change_extended_thinking);
      setIsAdmin(permissions.can_change_extended_thinking); // For simplicity, using same permission as admin check

      // If there's a locked extended thinking configuration, apply it
      if (permissions.locked_extended_thinking) {
        console.log('🔒 Setting UI to show locked extended thinking:', {
          enableExtendedThinking:
            permissions.locked_extended_thinking.enable_extended_thinking,
          thinkingBudgetTokens:
            permissions.locked_extended_thinking.thinking_budget_tokens,
          canChangeExtendedThinking: permissions.can_change_extended_thinking,
        });
        setEnableExtendedThinking(
          permissions.locked_extended_thinking.enable_extended_thinking,
        );
        setThinkingBudgetTokens(
          permissions.locked_extended_thinking.thinking_budget_tokens,
        );
      }
    } else {
      // If API call fails, default to permissions allowed
      setCanChangeExtendedThinking(true);
    }
  } catch (error) {
    console.error(
      'Error fetching extended thinking selection permissions:',
      error,
    );
    // Default to permissions allowed on error
    setCanChangeExtendedThinking(true);
  }
};

// Fetch temperature permissions
export const fetchTemperaturePermissions = async (
  agentName: string | undefined,
  setTemperatureSelectionPermissions: React.Dispatch<
    React.SetStateAction<TemperatureSelectionPermission | null>
  >,
  setCanChangeTemperature: React.Dispatch<React.SetStateAction<boolean>>,
  setSelectedTemperature: React.Dispatch<React.SetStateAction<number>>,
) => {
  if (!agentName) {
    // If no agent name provided, assume full permissions (backward compatibility)
    setTemperatureSelectionPermissions({
      can_change_temperature: true,
      username: '',
    });
    setCanChangeTemperature(true);
    return;
  }

  try {
    const response = await fetch(
      `${getBaseUrl()}/api/temperature-selection/permissions/${agentName}`,
      {
        credentials: 'include',
      },
    );

    if (response.ok) {
      const permissions: TemperatureSelectionPermission = await response.json();
      setTemperatureSelectionPermissions(permissions);
      setCanChangeTemperature(permissions.can_change_temperature);

      // If there's a locked temperature configuration, apply it
      if (permissions.locked_temperature) {
        console.log('🔒 Setting UI to show locked temperature:', {
          temperature: permissions.locked_temperature.temperature,
          canChangeTemperature: permissions.can_change_temperature,
        });
        setSelectedTemperature(permissions.locked_temperature.temperature);
      }
    } else {
      // If API call fails, default to permissions allowed
      setTemperatureSelectionPermissions({
        can_change_temperature: true,
        username: '',
      });
      setCanChangeTemperature(true);
    }
  } catch (error) {
    console.error('Error fetching temperature selection permissions:', error);
    // Default to permissions allowed on error
    setTemperatureSelectionPermissions({
      can_change_temperature: true,
      username: '',
    });
    setCanChangeTemperature(true);
  }
};
