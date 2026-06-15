import React, { ReactNode } from 'react';
import { message } from '@duxton-web/ui';
import { AxiosError } from 'axios';
import { IErrorData } from './apiHelper';
import ErrorMessage from '../components/ErrorMessage';

interface ShowErrorMessageProps {
  error?: AxiosError<IErrorData> | any;
  customMessage?: ReactNode;
  duration?: number;
  key?: string;
}

export const showErrorMessage = ({
  error,
  customMessage,
  duration = 3,
  key = '',
}: ShowErrorMessageProps): void => {
  let content: ReactNode =
    customMessage || error?.message || 'Something went wrong';

  if (error?.response?.data) {
    const { message: msg, reason } = error.response.data;

    content = React.createElement(ErrorMessage, {
      status: error.response.status,
      reason,
      message: msg,
    });
  }

  message.error({
    content,
    key,
    duration,
  });
};
