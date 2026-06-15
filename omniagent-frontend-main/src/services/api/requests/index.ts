import api from '@helpers/apiHelper';
import { HelloPayload, helloResponseSchema } from '../dto';

export const helloRequest = async (payload: HelloPayload) => {
  const { data } = await api.post('/v1/hello', payload);

  // parse the response by the schema (client side validation)
  return helloResponseSchema.parse(data);
};
