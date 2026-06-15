import { useMutation } from '@tanstack/react-query';
import { helloRequest } from '../requests';
import { HelloPayload } from '../dto';

export const useHelloRequest = () => {
  return useMutation({
    mutationFn: (payload: HelloPayload) => helloRequest(payload),
  });
};
