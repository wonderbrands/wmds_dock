# -*- coding: utf-8 -*-
def migrate(cr, version):
    cr.execute("""
        UPDATE ir_model_data
        SET module = 'wmds_dock'
        WHERE module = 'wmds'
          AND (
            name IN (
              'model_dock_storage', 'model_dock_log',
              'access_dock_storage_manager', 'access_dock_log_manager',
              'action_dock_storage', 'action_dock_log',
              'dock_menu', 'dock_storage_location_menu', 'dock_log_submenu',
              'view_dock_storage_list', 'view_dock_storage_form',
              'field_log_line__dock_log_id',
              'field_sale_order_ei__on_dock', 'field_sale_order_ei__dock_id',
              'field_stock_move__on_dock', 'field_stock_move__dock_id',
              'selection__dock_storage__state__available', 'selection__dock_storage__state__blocked'
            )
            OR name LIKE 'field_dock_storage__%%'
            OR name LIKE 'field_dock_log__%%'
          )
    """)
