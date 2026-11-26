def get_llm(agent_name: str, config: dict):
    # Default parameters
    provider = "google"
    model = "gemini-flash-latest"
    temperature = 0
    base_url = None
    api_key = None

    if config and "llm_config" in config and agent_name in config["llm_config"]:
        agent_config = config["llm_config"][agent_name]
        provider = agent_config.get("provider", provider)
        model = agent_config.get("model", model)
        temperature = agent_config.get("temperature", temperature)
        base_url = agent_config.get("base_url", base_url)
        api_key = agent_config.get("api_key", api_key)
    
    provider_clean = provider.lower()
    
    if provider_clean == "openai":
        from langchain_openai import ChatOpenAI
        kwargs = {"model": model, "temperature": temperature}
        if api_key: kwargs["api_key"] = api_key
        return ChatOpenAI(**kwargs)
    
    elif provider_clean == "anthropic":
        try:
            from langchain_anthropic import ChatAnthropic
            kwargs = {"model": model, "temperature": temperature}
            if api_key: kwargs["api_key"] = api_key
            return ChatAnthropic(**kwargs)
        except ImportError:
            raise ImportError(f"Missing package for {provider}. Run: pip install langchain-anthropic")
            
    elif provider_clean == "google":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            kwargs = {"model": model, "temperature": temperature}
            if api_key: kwargs["google_api_key"] = api_key
            return ChatGoogleGenerativeAI(**kwargs)
        except ImportError:
            raise ImportError(f"Missing package for {provider}. Run: pip install langchain-google-genai")

    elif provider_clean == "ollama":
        try:
            from langchain_ollama import ChatOllama
            return ChatOllama(
                model=model, 
                temperature=temperature, 
                base_url=base_url or "http://localhost:11434"
            )
        except ImportError:
            raise ImportError(f"Missing package for {provider}. Run: pip install langchain-ollama")

    elif provider_clean == "custom":
        from langchain_openai import ChatOpenAI
        if not base_url:
            raise ValueError(f"Agent {agent_name}: The 'custom' provider requires 'base_url' explicitly set!")
        return ChatOpenAI(
            model=model, 
            temperature=temperature, 
            base_url=base_url, 
            api_key=api_key or "not-needed" 
        )
            
    else:
        raise ValueError(f"Unsupported provider specified: {provider}")
