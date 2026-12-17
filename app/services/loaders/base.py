from abc import ABC, abstractmethod


class Loader(ABC):
    """Base class for all document loaders."""
    
    @abstractmethod
    async def load(self, source: str) -> str:
        """Load content from a source and return as text."""
        pass
