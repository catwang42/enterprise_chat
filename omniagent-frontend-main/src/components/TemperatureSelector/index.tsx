import { useState, useEffect, useRef } from 'react';
import { IoInformationCircle, IoThermometerOutline } from 'react-icons/io5';
import { getBaseUrl } from '@helpers/utilsHelper';

export interface TemperatureSelectionPermission {
  can_change_temperature: boolean;
  username: string;
  locked_temperature?: {
    agent_name: string;
    temperature: number;
    locked_by: string;
    locked_at: string;
  } | null;
}

export interface TemperatureConfiguration {
  agent_name: string;
  temperature: number;
  locked_by: string;
  locked_at: string;
}

interface TemperatureSelectorProps {
  selectedTemperature: number;
  onTemperatureChange: (temperature: number) => void;
  className?: string;
  isLocked?: boolean;
  lockedBy?: string;
  canChangeTemperature?: boolean;
  agentName?: string;
  scaleMax?: number; // 1.0 for providers like Anthropic, 2.0 for OpenAI/Gemini
}

// Minimal slider-only UI; presets removed for compactness

export default function TemperatureSelector({
  selectedTemperature,
  onTemperatureChange,
  className = '',
  isLocked = false,
  lockedBy = '',
  canChangeTemperature = true,
  agentName,
  scaleMax = 2.0
}: TemperatureSelectorProps) {

  const [permissions, setPermissions] = useState<TemperatureSelectionPermission | null>(null);
  const [isCheckingAdmin, setIsCheckingAdmin] = useState(false);
  const [isAdmin, setIsAdmin] = useState(false);

  const [showEffectiveTemperature, setShowEffectiveTemperature] = useState(false);
  const [effectiveTemperatureInfo, setEffectiveTemperatureInfo] = useState<any>(null);
  const [isOpen, setIsOpen] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  // Check admin permissions
  const checkAdminStatus = async () => {
    if (!agentName) return;

    setIsCheckingAdmin(true);
    try {
      const routeEndpoint = getBaseUrl();
      const response = await fetch(`${routeEndpoint}/api/temperature-selection/permissions/${agentName}`, {
        credentials: 'include'
      });

      if (response.ok) {
        const data: TemperatureSelectionPermission = await response.json();
        setPermissions(data);

        // Check if user has admin permissions (can lock/unlock temperatures)
        const adminResponse = await fetch(`${routeEndpoint}/api/temperature-selection/config`, {
          credentials: 'include'
        });
        setIsAdmin(adminResponse.ok);
      } else {
        setIsAdmin(false);
      }
    } catch (error) {
      console.error('Error checking admin status:', error);
      setIsAdmin(false);
    }
    setIsCheckingAdmin(false);
  };

  useEffect(() => {
    if (agentName) {
      checkAdminStatus();
    }
  }, [agentName]);



  // Show effective temperature info
  const showTemperatureInfo = async () => {
    if (!agentName) return;

    try {
      const routeEndpoint = getBaseUrl();
      const response = await fetch(`${routeEndpoint}/api/temperature-selection/effective-temperature/${agentName}`, {
        credentials: 'include'
      });

      if (response.ok) {
        const data = await response.json();
        setEffectiveTemperatureInfo(data);
        setShowEffectiveTemperature(true);
      }
    } catch (error) {
      console.error('Error fetching effective temperature info:', error);
    }
  };

  // Compact display helpers removed; only numeric value shown

  const isDisabled = isLocked && !canChangeTemperature;

  return (
    <>
      <div className={`relative ${className} align-middle`}>
        {/* Trigger Button */}
        <button
          onClick={() => setIsOpen((v) => !v)}
          className={`inline-flex items-center gap-2 px-2 py-1.5 text-sm rounded-xl border shadow-sm backdrop-blur-sm align-middle transition-all duration-200 ${
            isLocked
              ? 'bg-orange-100/20 dark:bg-orange-900/30 border-orange-200 dark:border-orange-700 cursor-not-allowed'
              : 'bg-white/50 dark:bg-gray-800/50 border-gray-200 dark:border-gray-600 hover:bg-white/90 dark:hover:bg-gray-800/90 cursor-pointer'
          }`}
          title="Adjust temperature"
          aria-haspopup="dialog"
          aria-expanded={isOpen}
        >
          <IoThermometerOutline className="w-4 h-4 text-emerald-600" />
          <span className={`tabular-nums ${isLocked
            ? 'text-orange-700 dark:text-orange-300'
            : 'text-gray-700 dark:text-gray-200'
          }`}>{selectedTemperature.toFixed(1)}</span>
          {isLocked && <span className="text-orange-600 ml-1" title={`Locked by ${lockedBy}`}>🔒</span>}
        </button>

        {/* Overlay for outside click and layering */}
        {isOpen && (
          <div className="fixed inset-0 z-[9998]" onClick={() => setIsOpen(false)} aria-hidden="true" />
        )}

        {/* Popover Panel */}
        {isOpen && (
          <div
            ref={popoverRef}
            className="absolute bottom-full left-0 mb-2 w-80 z-[9999] rounded-2xl border bg-white dark:bg-gray-800 border-gray-200/70 dark:border-gray-700/70 shadow-xl p-4"
            role="dialog"
            aria-label="Temperature settings"
          >
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-2 text-sm font-medium text-gray-800 dark:text-gray-100">
                <IoThermometerOutline className="w-4 h-4 text-emerald-600" />
                Temperature
              </div>
              <button onClick={() => setIsOpen(false)} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" aria-label="Close">✕</button>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">Precise</span>
              <input
                type="range"
                min={0}
                max={scaleMax}
                step={0.1}
                value={selectedTemperature}
                onChange={(e) => onTemperatureChange(parseFloat(e.target.value))}
                disabled={isDisabled}
                className={`flex-1 h-2 bg-gray-200 dark:bg-gray-700 rounded-lg appearance-none cursor-pointer slider ${isDisabled ? 'opacity-50 cursor-not-allowed' : 'hover:bg-gray-300 dark:hover:bg-gray-600'}`}
                style={{
                  background: isDisabled
                    ? undefined
                    : `linear-gradient(to right, #00B14F 0%, #00B14F ${(selectedTemperature / scaleMax) * 100}%, #e5e7eb ${(selectedTemperature / scaleMax) * 100}%, #e5e7eb 100%)`
                }}
              />
              <span className="text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">Creative</span>
            </div>
            <div className="mt-1 text-[10px] text-gray-400 dark:text-gray-500">
              0 = deterministic · {scaleMax === 1 ? '0.5' : '1.0'} = balanced · {scaleMax.toFixed(1)} = most creative
            </div>

            <div className="mt-3 text-xs text-gray-600 dark:text-gray-300 leading-relaxed">
              Tip: Use 0.0–0.3 for facts; {scaleMax === 1 ? '0.4–0.7' : '0.4–1.0'} for balanced writing; higher for brainstorming.
            </div>

            {isAdmin && agentName && (
              <div className="mt-3 flex items-center justify-end">
                <div className="flex items-center gap-2">
                  {agentName && (
                    <button onClick={showTemperatureInfo} className="p-1 text-gray-400 hover:text-gray-600 dark:hover:text-gray-300" title="Show effective temperature info">
                      <IoInformationCircle className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Effective Temperature Info Modal */}
      {showEffectiveTemperature && effectiveTemperatureInfo && (
        <div className="fixed inset-0 bg-black/50 z-[9999] flex items-center justify-center">
          <div className="bg-white dark:bg-gray-800 rounded-lg p-6 max-w-md w-full mx-4 shadow-xl">
            <div className="flex justify-between items-center mb-4">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
                Temperature Configuration: {effectiveTemperatureInfo.agent_name}
              </h3>
              <button
                onClick={() => setShowEffectiveTemperature(false)}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3">
              <div className="bg-gray-50 dark:bg-gray-700 rounded-lg p-3">
                <p className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">
                  {effectiveTemperatureInfo.message}
                </p>

                {effectiveTemperatureInfo.effective_temperature.is_locked ? (
                  <div className="space-y-2">
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600 dark:text-gray-400">Temperature:</span>
                      <span className="font-medium text-gray-900 dark:text-gray-100">
                        {effectiveTemperatureInfo.effective_temperature.temperature}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600 dark:text-gray-400">Locked by:</span>
                      <span className="font-medium text-gray-900 dark:text-gray-100">
                        {effectiveTemperatureInfo.effective_temperature.locked_by}
                      </span>
                    </div>
                    <div className="flex justify-between text-sm">
                      <span className="text-gray-600 dark:text-gray-400">Locked at:</span>
                      <span className="font-medium text-gray-900 dark:text-gray-100">
                        {new Date(effectiveTemperatureInfo.effective_temperature.locked_at).toLocaleString()}
                      </span>
                    </div>
                  </div>
                ) : (
                  <div className="text-sm text-gray-600 dark:text-gray-400">
                    Default temperature: {effectiveTemperatureInfo.effective_temperature.default_temperature || 0.0}
                  </div>
                )}
              </div>

              <div className="flex justify-between text-sm">
                <span className="text-gray-600 dark:text-gray-400">Can change:</span>
                <span className={`font-medium ${effectiveTemperatureInfo.user_can_change ? 'text-green-600' : 'text-red-600'}`}>
                  {effectiveTemperatureInfo.user_can_change ? 'Yes' : 'No'}
                </span>
              </div>
            </div>

            <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-600">
              <button
                onClick={() => setShowEffectiveTemperature(false)}
                className="w-full px-4 py-2 bg-gray-200 dark:bg-gray-700 text-gray-800 dark:text-gray-200 rounded-lg hover:bg-gray-300 dark:hover:bg-gray-600"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Custom Styles for Slider */}
      <style>{`
        .slider::-webkit-slider-thumb {
          appearance: none;
          height: 16px;
          width: 16px;
          border-radius: 50%;
          background: #00B14F;
          cursor: pointer;
          box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
        }

        .slider::-moz-range-thumb {
          height: 16px;
          width: 16px;
          border-radius: 50%;
          background: #00B14F;
          cursor: pointer;
          border: none;
          box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
        }

        .slider:disabled::-webkit-slider-thumb {
          background: #9CA3AF;
          cursor: not-allowed;
        }

        .slider:disabled::-moz-range-thumb {
          background: #9CA3AF;
          cursor: not-allowed;
        }
      `}</style>
    </>
  );
}
