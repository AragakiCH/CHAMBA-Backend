"""Motor de precios y reglas fiscales.

El cálculo es dominio puro: funciones sin base de datos, portadas de core.js del
simulador. Su única tabla, `parametros`, guarda las tasas y topes con los que calcula,
versionados para que un cambio no altere lo ya cotizado.
"""
