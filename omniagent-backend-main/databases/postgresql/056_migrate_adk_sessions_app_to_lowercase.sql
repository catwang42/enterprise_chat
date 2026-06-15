-- Migration: Update adk_sessions.app and app_name from display names to lowercase enum variable names
-- This changes values like "Insights Lab" to "insights_generation" (the AgentType enum key)

UPDATE adk_sessions
SET
    app = CASE app
        WHEN 'Insights Lab' THEN 'insights_generation'
        WHEN 'Insights powered by Data Agent' THEN 'insights_data_agent'
        WHEN 'MarketMuse' THEN 'marketmuse'
        WHEN 'Geo POI' THEN 'geo_poi'
        WHEN 'Finsight' THEN 'finsight'
        WHEN 'Country Insights' THEN 'country_insights'
        WHEN 'Medallion Architecture' THEN 'medallion_architecture'
        WHEN 'Instrumentation Validator' THEN 'instrumentation_validator'
        WHEN 'StatSig' THEN 'statsig'
        WHEN 'Data Quality Generator' THEN 'data_quality_generator'
        WHEN 'ContextIQ' THEN 'contextiq'
        WHEN 'Cortana' THEN 'cortana'
        WHEN 'Cortana Test' THEN 'cortana_test'
        WHEN 'MI6' THEN 'mi6'
        WHEN 'FinData Chimp' THEN 'findata_chimp'
        WHEN 'Jarvis' THEN 'jarvis'
        WHEN 'Jarvis Thailand' THEN 'jarvis_thailand'
        WHEN 'Top40 Impact Score Card' THEN 'top40_scorecard'
        WHEN 'ContractLab' THEN 'contractlab'
        WHEN 'GFB BI Hub' THEN 'gfb_bi_hub'
        WHEN 'CX Self Serve' THEN 'cx_self_serve'
        WHEN 'Expedite' THEN 'expedite'
        ELSE app
    END,
    app_name = CASE app_name
        WHEN 'Insights Lab' THEN 'insights_generation'
        WHEN 'Insights powered by Data Agent' THEN 'insights_data_agent'
        WHEN 'MarketMuse' THEN 'marketmuse'
        WHEN 'Geo POI' THEN 'geo_poi'
        WHEN 'Finsight' THEN 'finsight'
        WHEN 'Country Insights' THEN 'country_insights'
        WHEN 'Medallion Architecture' THEN 'medallion_architecture'
        WHEN 'Instrumentation Validator' THEN 'instrumentation_validator'
        WHEN 'StatSig' THEN 'statsig'
        WHEN 'Data Quality Generator' THEN 'data_quality_generator'
        WHEN 'ContextIQ' THEN 'contextiq'
        WHEN 'Cortana' THEN 'cortana'
        WHEN 'Cortana Test' THEN 'cortana_test'
        WHEN 'MI6' THEN 'mi6'
        WHEN 'FinData Chimp' THEN 'findata_chimp'
        WHEN 'Jarvis' THEN 'jarvis'
        WHEN 'Jarvis Thailand' THEN 'jarvis_thailand'
        WHEN 'Top40 Impact Score Card' THEN 'top40_scorecard'
        WHEN 'ContractLab' THEN 'contractlab'
        WHEN 'GFB BI Hub' THEN 'gfb_bi_hub'
        WHEN 'CX Self Serve' THEN 'cx_self_serve'
        WHEN 'Expedite' THEN 'expedite'
        ELSE app_name
    END
WHERE app IN ('Insights Lab', 'Insights powered by Data Agent', 'MarketMuse', 'Geo POI', 'Finsight', 'Country Insights', 'Medallion Architecture', 'Instrumentation Validator', 'StatSig', 'Data Quality Generator', 'ContextIQ', 'Cortana', 'Cortana Test', 'MI6', 'FinData Chimp', 'Jarvis', 'Jarvis Thailand', 'Top40 Impact Score Card', 'ContractLab', 'GFB BI Hub', 'CX Self Serve', 'Expedite')
   OR app_name IN ('Insights Lab', 'Insights powered by Data Agent', 'MarketMuse', 'Geo POI', 'Finsight', 'Country Insights', 'Medallion Architecture', 'Instrumentation Validator', 'StatSig', 'Data Quality Generator', 'ContextIQ', 'Cortana', 'Cortana Test', 'MI6', 'FinData Chimp', 'Jarvis', 'Jarvis Thailand', 'Top40 Impact Score Card', 'ContractLab', 'GFB BI Hub', 'CX Self Serve', 'Expedite');
