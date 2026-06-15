import React from 'react';
import { urlify } from '@utils/stringUtil';

interface ErrorMessageProps {
  status: number;
  reason: string;
  message: string;
}

const ErrorMessage: React.FC<ErrorMessageProps> = ({
  status,
  reason,
  message,
}) => {
  return (
    <>
      <b>
        [{status}] {reason}
      </b>
      : <span dangerouslySetInnerHTML={{ __html: urlify(message) }} />
    </>
  );
};

export default ErrorMessage;
