# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY


class DockController(http.Controller):

    @http.route('/wmds/v2/engine/post/validate_dock', type='json', auth='user', methods=['POST'], csrf=True)
    def validate_dock(self, **kw):
        try:
            dock_name = kw.get("dock")
            if not dock_name:
                return {'error': 'El nombre del DOCK es requerido', 'valid': False}

            dock_storage = request.env["dock.storage"].sudo().search([('name', '=', dock_name)], limit=1)
            if not dock_storage:
                return {'error': f'El DOCK {dock_name} no existe', 'valid': False}

            if dock_storage.state == 'blocked':
                return {'error': f'El DOCK {dock_name} ya está ocupado', 'valid': False}

            has_ei = request.env["sale.order.ei"].sudo().search_count([
                ('dock_id', '=', dock_storage.id),
                ('on_dock', '=', True)
            ]) > 0
            has_moves = request.env["stock.move"].sudo().search_count([
                ('dock_id', '=', dock_storage.id),
                ('on_dock', '=', True)
            ]) > 0

            return {
                "valid": True,
                "dock": dock_storage.name,
                "has_ecommerce": has_ei,
                "has_full": has_moves
            }
        except Exception as e:
            return {"error": str(e), "valid": False}

    @http.route('/wmds/v2/engine/post/move_bin_to_dock', type='json', auth='user', methods=['POST'], csrf=True)
    def move_bin_to_dock(self, **kw):
        try:
            bin_name = kw.get("bin")
            dock_name = kw.get("dock")
            operator_login = kw.get("operator")
            selected_packages = kw.get("selected_packages", [])

            if not bin_name or not dock_name or not operator_login:
                return {'error': 'Faltan datos: bin, dock u operator', 'ok': False}

            bin_storage = request.env["bin.storage"].sudo().search([('name', '=', bin_name)], limit=1)
            dock_storage = request.env["dock.storage"].sudo().search([('name', '=', dock_name)], limit=1)

            if not dock_storage or not bin_storage:
                return {'error': 'Bin o Dock no existe', 'ok': False}

            return bin_storage._wmds_move_to_dock(dock_storage, operator_login, selected_packages)

        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except Exception as e:
            request.env.cr.rollback()
            return {"error": str(e), "ok": False}

    @http.route('/wmds/v2/engine/get/active_docks', type='json', auth='user', methods=['POST'], csrf=True)
    def get_active_docks(self, **kw):
        try:
            docks = request.env["dock.storage"].sudo().search([])
            res = []
            for d in docks:
                move_count = request.env["stock.move"].sudo().search_count([('dock_id', '=', d.id), ('on_dock', '=', True)])
                ei_count = request.env["sale.order.ei"].sudo().search_count([('dock_id', '=', d.id), ('on_dock', '=', True)])
                if move_count > 0 or ei_count > 0:
                    res.append({
                        "id": d.id,
                        "name": d.name,
                        "has_ecommerce": ei_count > 0,
                        "has_full": move_count > 0,
                        "total_items": ei_count + move_count
                    })
            return res
        except Exception as e:
            return {"error": str(e)}

    @http.route('/wmds/v2/engine/get/available_docks', type='json', auth='user', methods=['POST'], csrf=True)
    def get_available_docks(self, **kw):
        try:
            docks = request.env["dock.storage"].sudo().search([('state', '=', 'available')])
            return [{"id": d.id, "name": d.name} for d in docks]
        except Exception as e:
            return {"error": str(e)}

    @http.route('/wmds/v2/engine/get/dock_contents', type='json', auth='user', methods=['POST'], csrf=True)
    def get_dock_contents(self, **kw):
        try:
            dock_name = kw.get("dock")
            dock = request.env["dock.storage"].sudo().search([('name', '=', dock_name)], limit=1)
            if not dock:
                return {"error": "Dock no encontrado"}

            ei_tags = request.env["sale.order.ei"].sudo().search([
                ('dock_id', '=', dock.id),
                ('on_dock', '=', True)
            ])
            moves = request.env["stock.move"].sudo().search([
                ('dock_id', '=', dock.id),
                ('on_dock', '=', True)
            ])

            package_details = []
            for tag in ei_tags:
                tag_so = tag.so_id if tag.so_id else False
                package_details.append({
                    "name": tag.display_name_custom,
                    "so": tag_so.name if tag_so else "N/A",
                    "is_full": False,
                    "sla_priority_level": getattr(tag_so, 'sla_priority_level', 'normal') if tag_so else 'normal',
                    "sla_priority_label": getattr(tag_so, 'sla_priority_label', '') if tag_so else '',
                    "sla_date": getattr(tag_so, 'sla_date', False) if tag_so else False,
                })
            for m in moves:
                pick = m.picking_id
                pick_so = pick.sale_id if pick else False
                package_details.append({
                    "name": f"{m.product_id.display_name} ({int(m.quantity)})",
                    "so": (pick_so.name if pick_so else (pick.name or "N/A")) if pick else "N/A",
                    "is_full": True,
                    "move_id": m.id,
                    "qty": m.quantity,
                    "sla_priority_level": getattr(pick_so, 'sla_priority_level', 'normal') if pick_so else 'normal',
                    "sla_priority_label": getattr(pick_so, 'sla_priority_label', '') if pick_so else '',
                    "sla_date": getattr(pick_so, 'sla_date', False) if pick_so else False,
                })

            return {
                "dock": dock.name,
                "package_details": package_details,
                "has_ecommerce": len(ei_tags) > 0,
                "has_full": len(moves) > 0
            }
        except Exception as e:
            return {"error": str(e)}
