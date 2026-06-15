import { z } from 'zod';

export const helloPayloadSchema = z.object({
  name: z.string(),
});

export const helloResponseSchema = z.object({
  message: z.string(),
});

// infer the type from the schema
export type HelloPayload = z.infer<typeof helloPayloadSchema>;
export type HelloResponse = z.infer<typeof helloResponseSchema>;
