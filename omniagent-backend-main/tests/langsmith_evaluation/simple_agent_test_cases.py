from pydantic import BaseModel


class SimpleAgentTestCase(BaseModel):
    # this class defines how we define the examples/test cases for our agent
    TestCaseName: str
    TestCaseDescription: str
    UserInput: str
    ChatHistory: list[dict] = []
    EvalMustMention: list[str] = []
    ExpectedOutput: str


# define and add your test cases here
simple_agent_test_case_datas: list[SimpleAgentTestCase] = [
    SimpleAgentTestCase(
        TestCaseName="common_test_case_1",
        TestCaseDescription="Common Test Case 1",
        UserInput="What is 1 + 1?",
        EvalMustMention=["2"],
        ExpectedOutput="1 + 1 = 2",
    ),
    SimpleAgentTestCase(
        TestCaseName="chat_history_test_case_2",
        TestCaseDescription="Chat History Test Case 2",
        UserInput="What was my previous question",
        EvalMustMention=["What is 1 + 1"],
        ExpectedOutput="What is 1 + 1",
        ChatHistory=[
            {"type": "human", "content": "What is 1 + 1"},
            {"type": "ai", "content": "1 + 1 = 2"},
        ],
    ),
]
