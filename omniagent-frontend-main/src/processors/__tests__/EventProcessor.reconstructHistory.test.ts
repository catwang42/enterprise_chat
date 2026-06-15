import { reconstructMessagesFromHistoryFormat } from '../EventProcessor';

describe('reconstructMessagesFromHistoryFormat', () => {
  it('strips prefix, sets isUser=true for invoker, isUser=false+sender for other', () => {
    const msgs = [
      {
        role: 'user',
        content: 'Alice: hello there',
        timestamp: 1,
        message_type: 'slack_thread_context',
        sender: 'Alice',
        is_invoker: true,
      },
      {
        role: 'user',
        content: 'Bob: good morning',
        timestamp: 2,
        message_type: 'slack_thread_context',
        sender: 'Bob',
        is_invoker: false,
      },
    ];
    const result = reconstructMessagesFromHistoryFormat(msgs);
    expect(result[0].text).toBe('hello there');
    expect(result[0].isUser).toBe(true);
    expect(result[0].sender).toBeUndefined();
    expect(result[1].text).toBe('good morning');
    expect(result[1].isUser).toBe(false);
    expect(result[1].sender).toBe('Bob');
  });

  it('does not over-strip when message body itself contains ": "', () => {
    const msgs = [
      {
        role: 'user',
        content: 'Bob: Error: timeout occurred',
        timestamp: 1,
        message_type: 'slack_thread_context',
        sender: 'Bob',
        is_invoker: false,
      },
    ];
    const result = reconstructMessagesFromHistoryFormat(msgs);
    expect(result[0].text).toBe('Error: timeout occurred');
  });

  it('falls back to role=user for legacy rows without is_invoker', () => {
    const msgs = [
      {
        role: 'user',
        content: 'U01ABC: old message',
        timestamp: 1,
        message_type: 'slack_thread_context',
        sender: 'U01ABC',
        is_invoker: undefined,
      },
    ];
    const result = reconstructMessagesFromHistoryFormat(msgs);
    expect(result[0].isUser).toBe(true);
    expect(result[0].text).toBe('old message');
  });

  it('falls back to role=user when is_invoker is null (pre-deploy rows)', () => {
    const msgs = [
      {
        role: 'user',
        content: 'Other: hi',
        timestamp: 1,
        message_type: 'slack_thread_context',
        sender: 'Other',
        is_invoker: null,
      },
    ];
    const result = reconstructMessagesFromHistoryFormat(msgs);
    expect(result[0].isUser).toBe(true);
    expect(result[0].text).toBe('hi');
    expect(result[0].sender).toBeUndefined();
  });
});
