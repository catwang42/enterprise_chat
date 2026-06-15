-- Rename ContractLab to ProcureLab (display name, tagline, sub-description)
-- agent_name 'contractlab' is unchanged — only user-facing display fields are updated

UPDATE agent_type_definitions
SET
    app_name         = 'ProcureLab',
    home_description = 'The AI-powered intelligence engine for procurement'
WHERE agent_name = 'contractlab';

UPDATE agent_welcome_configs
SET
    long_description     = 'Turn dense contracts and fragmented vendor data into actionable strategy. Instantly surface renewal deadlines, preferred supplier lists and optimizing vendor performance—all through natural language.',
    sample_prompts_title = 'Try these procurement intelligence queries:'
WHERE agent_name = 'contractlab';
