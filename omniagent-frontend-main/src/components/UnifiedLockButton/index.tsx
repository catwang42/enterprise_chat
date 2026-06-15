import { useState, useEffect } from 'react';
import { IoLockClosed, IoLockOpen, IoInformationCircle } from 'react-icons/io5';
import {
  UnifiedLockService,
  UnifiedLockStatus,
  UnifiedLockRequest,
} from '@src/services/unifiedLockService';
import { useTilePermissions } from '@hooks/useTilePermissions';
import {
  getEffectiveUserModelConfig,
  saveUserModelPreference,
  unlockUserModelPreference,
  getEffectiveUserTemperatureConfig,
  saveUserTemperaturePreference,
  unlockUserTemperaturePreference,
} from '@src/services/mcpUserLockService';

interface UnifiedLockButtonProps {
  agentName: string;
  currentConfiguration: UnifiedLockRequest;
  onLockStateChange?: (lockState: UnifiedLockStatus) => void;
  className?: string;
  size?: 'sm' | 'md' | 'lg';
}

export default function UnifiedLockButton({
  agentName,
  currentConfiguration,
  onLockStateChange,
  className = '',
  size = 'md',
}: UnifiedLockButtonProps) {
  const [lockStatus, setLockStatus] = useState<UnifiedLockStatus>({
    model_locked: false,
    temperature_locked: false,
    extended_thinking_locked: false,
    any_locked: false,
    all_locked: false,
  });
  const [isLoading, setIsLoading] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [showTooltip, setShowTooltip] = useState(false);

  // Use tile permissions hook to check admin access
  const { canEditTile, loading: permissionsLoading } = useTilePermissions();
  const isAdmin = canEditTile(agentName);
  const isUserLevelLock = agentName === 'insights_generation';

  // Load initial lock state
  useEffect(() => {
    loadLockState();
  }, [agentName]);

  const loadLockState = async () => {
    if (!agentName) return;

    setIsLoading(true);
    try {
      if (isUserLevelLock) {
        // For Insights Lab, use user-level lock APIs
        // Lock status is determined by checking locked_by:
        // - If locked_by is NULL/undefined/empty → unlocked (isLocked = false)
        // - If locked_by has a value → locked (isLocked = true)
        const [modelConfig, temperatureConfig] = await Promise.all([
          getEffectiveUserModelConfig(agentName),
          getEffectiveUserTemperatureConfig(agentName),
        ]);

        // Determine model lock status
        let modelLocked = false;
        let modelLockedBy: string | undefined;
        if (modelConfig?.effective_model_configuration) {
          const ec = modelConfig.effective_model_configuration;
          modelLocked = !!(ec.locked_by && ec.locked_by.trim() !== '');
          modelLockedBy = ec.locked_by || undefined;
        }

        // Determine temperature lock status
        let temperatureLocked = false;
        let temperatureLockedBy: string | undefined;
        if (temperatureConfig?.effective_temperature) {
          const ec = temperatureConfig.effective_temperature;
          temperatureLocked = !!(ec.locked_by && ec.locked_by.trim() !== '');
          temperatureLockedBy = ec.locked_by || undefined;
        }

        const anyLocked = modelLocked || temperatureLocked;
        const allLocked = modelLocked && temperatureLocked;

        const status: UnifiedLockStatus = {
          model_locked: modelLocked,
          temperature_locked: temperatureLocked,
          extended_thinking_locked: false, // Extended thinking lock not yet implemented for user-level
          any_locked: anyLocked,
          all_locked: allLocked,
          model_locked_by: modelLockedBy,
          temperature_locked_by: temperatureLockedBy,
        };

        // Create new object reference to ensure React detects the change
        const newStatus: UnifiedLockStatus = { ...status };
        setLockStatus(newStatus);
        onLockStateChange?.(newStatus);
      } else {
        // For other tiles, use admin-level unified lock service
        const status = await UnifiedLockService.getLockStatus(agentName);
        setLockStatus(status);
        onLockStateChange?.(status);
      }
    } catch (error) {
      console.error('Error loading lock state:', error);
    }
    setIsLoading(false);
  };

  const handleUnifiedLock = async () => {
    if (!agentName) return;
    // For Insights Lab, allow user-level locks (no admin check)
    // For other tiles, require admin access
    if (!isUserLevelLock && !isAdmin) return;

    setIsProcessing(true);
    try {
      if (isUserLevelLock) {
        // User-level lock for Insights Lab
        if (lockStatus.any_locked) {
          // Unlock user preferences (both model and temperature)
          const [modelResult, temperatureResult] = await Promise.all([
            lockStatus.model_locked ? unlockUserModelPreference(agentName) : Promise.resolve({ success: true, message: '' }),
            lockStatus.temperature_locked ? unlockUserTemperaturePreference(agentName) : Promise.resolve({ success: true, message: '' }),
          ]);

          if (modelResult.success && temperatureResult.success) {
            // Immediately update state optimistically (unlock everything)
            const optimisticStatus: UnifiedLockStatus = {
              model_locked: false,
              temperature_locked: false,
              extended_thinking_locked: false,
              any_locked: false,
              all_locked: false,
            };
            setLockStatus(optimisticStatus);
            onLockStateChange?.(optimisticStatus);

            // Also refresh from backend to ensure consistency
            await new Promise(resolve => setTimeout(resolve, 300));
            await loadLockState();
          } else {
            const errorMsg = modelResult.success ? temperatureResult.message : modelResult.message;
            alert(`Failed to unlock preferences: ${errorMsg}`);
          }
        } else {
          // Lock user preferences with current values (both model and temperature)
          const [modelResult, temperatureResult] = await Promise.all([
            saveUserModelPreference(agentName, {
              model_provider: currentConfiguration.model_provider,
              model_name: currentConfiguration.model_name,
              model_id: currentConfiguration.model_id,
            }),
            saveUserTemperaturePreference(agentName, {
              temperature: currentConfiguration.temperature,
            }),
          ]);

          if (modelResult.success && temperatureResult.success) {
            // Immediately update state optimistically
            const modelConfig = modelResult.configuration as any;
            const temperatureConfig = temperatureResult.configuration as any;

            const modelLocked = !!(modelConfig?.locked_by && modelConfig.locked_by.trim() !== '');
            const temperatureLocked = !!(temperatureConfig?.locked_by && temperatureConfig.locked_by.trim() !== '');
            const anyLocked = modelLocked || temperatureLocked;
            const allLocked = modelLocked && temperatureLocked;

            const optimisticStatus: UnifiedLockStatus = {
              model_locked: modelLocked,
              temperature_locked: temperatureLocked,
              extended_thinking_locked: false,
              any_locked: anyLocked,
              all_locked: allLocked,
              model_locked_by: modelConfig?.locked_by || undefined,
              temperature_locked_by: temperatureConfig?.locked_by || undefined,
            };
            setLockStatus(optimisticStatus);
            onLockStateChange?.(optimisticStatus);

            // Also refresh from backend to ensure consistency
            await new Promise(resolve => setTimeout(resolve, 300));
            await loadLockState();
          } else {
            const errorMsg = modelResult.success ? temperatureResult.message : modelResult.message;
            alert(`Failed to lock preferences: ${errorMsg}`);
          }
        }
      } else if (lockStatus.any_locked) {
        // Admin-level lock for other tiles - Unlock all configurations
        const result = await UnifiedLockService.unlockAll(agentName);

        if (result.success) {
          // Refresh lock state
          await loadLockState();
        } else {
          const errorMsg = result.errors
            ? result.errors.join('\n')
            : result.message;
          alert(`Failed to unlock configurations:\n${errorMsg}`);
        }
      } else {
        // Admin-level lock for other tiles - Lock all configurations with current values
        const result = await UnifiedLockService.lockAll(
          agentName,
          currentConfiguration,
        );

        if (result.success) {
          // Refresh lock state
          await loadLockState();
        } else {
          const errorMsg = result.errors
            ? result.errors.join('\n')
            : result.message;
          alert(`Failed to lock configurations:\n${errorMsg}`);
        }
      }
    } catch (error) {
      console.error('Error in unified lock operation:', error);
      alert(
        `Error: ${error instanceof Error ? error.message : 'Unknown error'}`,
      );
    }
    setIsProcessing(false);
  };

  // Don't show the button if:
  // - Permissions are loading
  // - For non-Insights Lab tiles: user is not admin
  // - Agent name is missing
  if (
    permissionsLoading ||
    !agentName ||
    (!isUserLevelLock && !isAdmin)
  ) {
    return null;
  }

  // Get lock summary (only for admin-level locks, not user-level)
  const lockSummary = isUserLevelLock
    ? 'Model locked by you'
    : UnifiedLockService.getLockSummary(lockStatus);

  // Size configurations
  const sizeClasses = {
    sm: 'p-1.5 text-sm',
    md: 'p-2 text-base',
    lg: 'p-2.5 text-lg',
  };

  const iconSizes = {
    sm: 'w-4 h-4',
    md: 'w-5 h-5',
    lg: 'w-6 h-6',
  };

  const getButtonStyle = () => {
    if (lockStatus.all_locked) {
      return 'text-orange-600 dark:text-orange-400 hover:bg-orange-100 dark:hover:bg-orange-900/30 border-orange-200 dark:border-orange-700';
    }
    if (lockStatus.any_locked) {
      return 'text-yellow-600 dark:text-yellow-400 hover:bg-yellow-100 dark:hover:bg-yellow-900/30 border-yellow-200 dark:border-yellow-700';
    }
    return 'text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 border-gray-200 dark:border-gray-600';
  };

  const getButtonTitle = () => {
    if (isUserLevelLock) {
      // User-level lock tooltip for Insights Lab
      if (lockStatus.any_locked) {
        return 'Unlock your preferences (Model)';
      }
      return 'Lock your current settings (Model)';
    }
    // Admin-level lock tooltip for other tiles
    if (lockStatus.any_locked) {
      return `Unlock all configurations\n${lockSummary}`;
    }
    return 'Lock all current settings (Model, Temperature)';
  };

  const getButtonText = () => {
    if (isUserLevelLock) {
      // User-level lock text for Insights Lab
      if (lockStatus.any_locked) {
        return 'Locked';
      }
      return 'Lock';
    }
    // Admin-level lock text for other tiles
    if (lockStatus.all_locked) {
      return 'All Locked';
    }
    if (lockStatus.any_locked) {
      return 'Partially Locked';
    }
    return 'Lock All';
  };

  const getLockedByUsername = () => {
    if (isUserLevelLock) {
      // For user-level locks, show "you" instead of username
      return lockStatus.model_locked_by ? 'you' : 'admin';
    }
    return (
      lockStatus.model_locked_by ||
      lockStatus.temperature_locked_by ||
      lockStatus.extended_thinking_locked_by ||
      'admin'
    );
  };

  return (
    <div className={`relative ${className}`}>
      <button
        onClick={handleUnifiedLock}
        disabled={isLoading || isProcessing}
        onMouseEnter={() => setShowTooltip(true)}
        onMouseLeave={() => setShowTooltip(false)}
        className={`
          ${sizeClasses[size]}
          ${getButtonStyle()}
          rounded-lg border backdrop-blur-sm transition-all duration-200
          hover:shadow-sm active:scale-95 flex items-center gap-2
          ${isLoading || isProcessing ? 'opacity-50 cursor-not-allowed' : 'hover:scale-105'}
        `}
        title={getButtonTitle()}
      >
        {isLoading || isProcessing ? (
          <span className="animate-spin">⟳</span>
        ) : lockStatus.any_locked ? (
          <IoLockClosed className={iconSizes[size]} />
        ) : (
          <IoLockOpen className={iconSizes[size]} />
        )}

        {/* Show text based on size and lock status */}
        {size !== 'sm' ? (
          <span className="font-medium text-xs">{getButtonText()}</span>
        ) : lockStatus.any_locked ? (
          <span className="font-medium text-xs">
            Locked by {getLockedByUsername()}
          </span>
        ) : null}

        {/* Info icon for partially locked state */}
        {lockStatus.any_locked && !lockStatus.all_locked && size !== 'sm' && (
          <IoInformationCircle className="w-3 h-3 opacity-70" />
        )}
      </button>

      {/* Tooltip */}
      {showTooltip && (
        <div className="absolute bottom-full left-1/2 transform -translate-x-1/2 mb-2 px-3 py-2 bg-black dark:bg-gray-900 text-white text-xs rounded-lg shadow-lg z-50 whitespace-nowrap">
          <div className="font-medium">{getButtonText()}</div>
          <div className="text-gray-300 mt-1">{lockSummary}</div>
          {lockStatus.any_locked && (
            <div className="text-gray-400 mt-1 text-xs">
              Click to unlock all
            </div>
          )}

          {/* Tooltip arrow */}
          <div className="absolute top-full left-1/2 transform -translate-x-1/2 border-4 border-transparent border-t-black dark:border-t-gray-900"></div>
        </div>
      )}
    </div>
  );
}
