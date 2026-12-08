# -*- coding: utf-8 -*-
{
    'name': 'WMDs · Dock',
    'summary': 'Módulo de almacenamiento y operaciones en DOCK para WMDs',
    'version': '18.0.1.0.0',
    'category': 'Inventory/Inventory',
    'author': 'Wonderbrands',
    'license': 'LGPL-3',
    'depends': ['wmds', 'wmds_bin'],
    'data': [
        'security/ir.model.access.csv',
        'views/dock_views.xml',
    ],
    'application': False,
    'installable': True,
}
