# -*- coding: utf-8 -*-
import logging

from odoo import models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class DockOperations(models.Model):
    """Operaciones de traslado de BIN a DOCK."""
    _inherit = "bin.storage"

    def _wmds_move_to_dock(self, dock, operator_login, selected_packages=None):
        """Mueve el contenido (o la selección) de este BIN al DOCK y libera el BIN si queda vacío."""
        self.ensure_one()
        if self.state != 'blocked':
            raise UserError(f"El BIN {self.name} debe estar bloqueado para poder ser trasladado a DOCK.")

        ei_domain = [('bin_id', '=', self.id), ('on_bin', '=', True)]
        move_domain = [('bin_id', '=', self.id), ('on_bin', '=', True)]

        if selected_packages:
            ei_names = [p['name'] for p in selected_packages if not p.get('is_full')]
            move_ids = [p['move_id'] for p in selected_packages if p.get('is_full')]
            ei_domain.append(('display_name_custom', 'in', ei_names) if ei_names else ('id', '=', 0))
            move_domain.append(('id', 'in', move_ids) if move_ids else ('id', '=', 0))

        ei_tags = self.env["sale.order.ei"].sudo().search(ei_domain)
        moves = self.env["stock.move"].sudo().search(move_domain)

        dock_domain = [('dock_id', '=', dock.id), ('on_dock', '=', True)]
        if ei_tags and self.env["stock.move"].sudo().search_count(dock_domain):
            raise UserError('El DOCK ya contiene productos de fulfillment. No se pueden mezclar con pedidos.')
        if moves and self.env["sale.order.ei"].sudo().search_count(dock_domain):
            raise UserError('El DOCK ya contiene pedidos. No se pueden mezclar con fulfillment.')

        operator = self._wmds_operator(operator_login)
        operator_name = operator.name if operator else "Desconocido"
        user_id = operator.id or False

        dock_log = self.env["dock.log"].sudo().search([
            ('dock_id', '=', dock.id),
            ('bin_id', '=', self.id)
        ], limit=1) or self.env["dock.log"].sudo().create({
            'dock_id': dock.id,
            'bin_id': self.id
        })

        dock_vals = {
            'on_bin': False,
            'bin_id': False,
            'bin_since': False,
            'on_dock': True,
            'dock_id': dock.id,
        }

        ei_tags.write(dock_vals)
        ei_messages = {
            tag.id: f"El operador {operator_name} movió el paquete {tag.display_name_custom} del {self.name} al DOCK {dock.name}"
            for tag in ei_tags
        }
        log_lines = [{
            "operator_id": user_id,
            "qty": 1,
            "message": ei_messages[tag.id],
            "dock_log_id": dock_log.id
        } for tag in ei_tags]
        wmds_logs = self._wmds_ei_log_vals(ei_tags, ei_messages, user_id)

        moves.write({
            'on_bin': False,
            'bin_id': False,
            'on_dock': True,
            'dock_id': dock.id,
        })
        log_lines += [{
            "operator_id": user_id,
            "qty": move.quantity,
            "message": f"El operador {operator_name} movió el producto {move.product_id.display_name} del {self.name} al DOCK {dock.name}",
            "dock_log_id": dock_log.id
        } for move in moves]

        pickings = moves.picking_id
        wmds_logs += [{
            "batch_pick": batch.id,
            "log": f"Lote {batch.name} movido a DOCK {dock.name} por {operator_name}",
            "user": user_id,
        } for batch in pickings.batch_id]
        wmds_logs += [{
            "pick": picking.id,
            "log": f"Traslado {picking.name} movido a DOCK {dock.name} por {operator_name}",
            "user": user_id,
        } for picking in pickings.filtered(lambda p: not p.batch_id)]

        self.env["log.line"].sudo().create(log_lines)
        self.env["wmds.log"].sudo().create(wmds_logs)

        remaining_ei, remaining_moves = self._wmds_bin_contents()
        if not remaining_ei and not remaining_moves:
            self.write({
                'state': 'available',
                'carrier_id': False,
                'origin_doc': False,
            })

        return {"ok": True, "moved_packages": len(ei_tags) + len(moves)}
