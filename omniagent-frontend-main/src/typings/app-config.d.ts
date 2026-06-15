declare interface AppConfig {
  uri?: string;
  appId?: string;
  appEnv?: string;
  google?: {
    clientId: string;
  };
}

declare interface Enterprise {
  config: AppConfig;
  storage: Storage;
}

declare interface Window {
  Enterprise?: Enterprise & typeof Enterprise;
}
