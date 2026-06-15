"""
Repository for managing city data with caching capabilities.
"""
import logging
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.storage.models import City
# FunnelyticsService import removed to avoid circular imports

logger = logging.getLogger(__name__)


class CityRepository:
    """Repository for managing cached city data"""

    def __init__(self, db: Session):
        self.db = db

    def get_all_cities(self, country_code: Optional[str] = None, search_term: Optional[str] = None) -> List[City]:
        """
        Get all cities from cache, optionally filtered by country or search term.
        
        Args:
            country_code: Filter by country code (e.g., 'SG', 'MY')
            search_term: Search term to filter city names
            
        Returns:
            List of City objects
        """
        query = self.db.query(City)
        
        if country_code:
            query = query.filter(City.country_code == country_code.upper())
            
        if search_term:
            query = query.filter(City.city_name.ilike(f'%{search_term}%'))
            
        return query.order_by(City.city_name).all()

    def get_cities_as_dict(self, country_code: Optional[str] = None, search_term: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Get cities as dictionary format for API responses.
        
        Args:
            country_code: Filter by country code
            search_term: Search term to filter city names
            
        Returns:
            List of dictionaries with city data
        """
        cities = self.get_all_cities(country_code, search_term)
        return [
            {
                "city_name": city.city_name,
                "country_code": city.country_code,
                "country_name": city.country_name
            }
            for city in cities
        ]

    def get_city_count(self) -> int:
        """Get total number of cities in cache"""
        return self.db.query(City).count()

    def is_cache_empty(self) -> bool:
        """Check if city cache is empty"""
        return self.get_city_count() == 0
